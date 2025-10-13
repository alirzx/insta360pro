import requests
import datetime
import json
import os
from bs4 import BeautifulSoup  # pip install beautifulsoup4

class Insta360ProCamera:
    def __init__(self, ip="192.168.1.188"):
        self.ip = ip
        self.cmd_url = f"http://{ip}:20000/osc/commands/execute"
        self.state_url = f"http://{ip}:20000/osc/state"
        self.file_base = f"http://{ip}:8000"
        self.fingerprint = ""
        self.headers = {"Content-Type": "application/json"}

    def _post(self, payload):
        if self.fingerprint:
            self.headers["Fingerprint"] = self.fingerprint
        print(f"➡ Sending POST to {self.cmd_url} with payload:\n{json.dumps(payload, indent=2)}")
        resp = requests.post(self.cmd_url, headers=self.headers, json=payload, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        print(f"⬅ Response:\n{json.dumps(data, indent=2)}")
        if data.get("state") in ["exception", "error"]:
            desc = data.get("error", {}).get("description", "Unknown error")
            raise RuntimeError(desc)
        return data

    def connect(self, retry=3, delay=3):
        now = datetime.datetime.utcnow().strftime("%m%d%H%M%Y.%S")
        payload = {"name": "camera._connect", "parameters": {"hw_time": now, "time_zone": "GMT+00:00"}}
        for attempt in range(retry):
            try:
                data = self._post(payload)
                self.fingerprint = data.get("results", {}).get("Fingerprint", "")
                if not self.fingerprint:
                    raise RuntimeError("No fingerprint returned by camera.")
                print("✅ Connected. Fingerprint:", self.fingerprint)
                return data
            except RuntimeError as e:
                print(f"⚠ Attempt {attempt+1}: {e}")
        raise RuntimeError("Failed to connect after multiple attempts.")

    def get_state(self):
        try:
            resp = requests.get(self.state_url, headers=self.headers, timeout=5)
            resp.raise_for_status()
            data = resp.json()
            print(f"⬅ Camera state:\n{json.dumps(data, indent=2)}")
            return data
        except Exception as e:
            print(f"⚠ Could not get state (ignored): {e}")
            return {}

    def take_picture(self, width=4000, height=3000):
        # Attempt picture regardless of camera state
        try:
            self.get_state()  # optional logging
        except Exception:
            pass

        payload = {
            "name": "camera._takePicture",
            "parameters": {
                "origin": {"mime": "jpeg", "width": width, "height": height, "saveOrigin": True},
                "stitching": {"mode": "pano", "mime": "jpeg", "width": 7680, "height": 3840,
                              "map": "equirectangular", "algorithm": "normal"}
            }
        }
        return self._post(payload)

    def list_files(self, storage_path="/storage"):
        url = f"{self.file_base}{storage_path}"
        print(f"➡ Listing files from {url}")
        try:
            resp = requests.get(url, timeout=5)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")
            files = [a["href"] for a in soup.find_all("a") if a.get("href")]
            print(f"⬅ Files:\n{files}")
            return files
        except Exception as e:
            print(f"❌ Failed to list files: {e}")
            return []

    def download_file(self, remote_path, local_dir="./downloads"):
        if not os.path.exists(local_dir):
            os.makedirs(local_dir)
        url = f"{self.file_base}{remote_path}"
        local_file = os.path.join(local_dir, os.path.basename(remote_path))
        print(f"➡ Downloading file from {url}")
        r = requests.get(url, stream=True)
        r.raise_for_status()
        with open(local_file, "wb") as f:
            for chunk in r.iter_content(chunk_size=8192):
                f.write(chunk)
        print(f"✅ Downloaded {remote_path} → {local_file}")
        return local_file

    def diagnose(self):
        print(f"Checking camera {self.ip} ports...")
        for port in [8000, 20000]:
            try:
                r = requests.get(f"http://{self.ip}:{port}", timeout=2)
                print(f"Port {port}: OPEN → {r.status_code}")
            except Exception as e:
                print(f"Port {port}: CLOSED → {e}")

if __name__ == "__main__":
    cam = Insta360ProCamera("192.168.1.188")
    try:
        cam.diagnose()
        cam.connect()

        # Take a picture immediately
        picture = cam.take_picture()
        print("📷 Picture taken:", picture)

        # List files and download latest JPEG
        files = cam.list_files("/storage")
        if files:
            latest_file = sorted([f for f in files if f.lower().endswith(".jpg")])[-1]
            local_path = cam.download_file(f"/storage/{latest_file}")
            print("📥 Local file path:", local_path)
        else:
            print("❌ No files found to download.")

    except Exception as e:
        print("❌ Error:", e)
