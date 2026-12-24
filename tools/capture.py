"""Run the real browser application and capture its example workflow.

Development-only dependency: playwright. Uses installed Chrome on Windows.
"""
import json
from pathlib import Path
import sys
import tempfile
import threading
import zipfile
from hashlib import sha256
from playwright.sync_api import sync_playwright,expect

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from fieldwork.server import Server
from fieldwork.workspace import Workspace

def main():
    with tempfile.TemporaryDirectory() as tmp, Server(("127.0.0.1",0),Workspace(Path(tmp)/"data.sqlite3")) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with sync_playwright() as p:
                chrome=Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
                browser=p.chromium.launch(executable_path=str(chrome) if chrome.exists() else None,headless=True)
                page=browser.new_page(viewport={"width":1440,"height":900},accept_downloads=True)
                errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
                page.goto(f"http://127.0.0.1:{server.server_port}/")
                expect(page.locator("#status")).to_have_text("Ready.")
                page.click("#demo")
                expect(page.locator("#status")).to_have_text("Query completed.")
                expect(page.locator("#result tbody tr")).to_have_count(4)
                page.get_by_role("button",name="Profile",exact=True).first.click()
                expect(page.locator("#status")).to_have_text("Profile completed.")
                expect(page.locator("#profile")).to_be_visible()
                page.screenshot(path=str(ROOT/"docs/workspace.png"),full_page=True)
                page.check("#sources")
                with page.expect_download() as d:page.click("#export")
                with zipfile.ZipFile(d.value.path()) as z:
                    manifest=json.loads(z.read("manifest.json"))
                    assert manifest["row_count"]==4
                    assert set(manifest["sha256"])=={"query.sql","result.csv","result.json","sources/sites.csv","sources/readings.csv"}
                    for name,digest in manifest["sha256"].items():assert sha256(z.read(name)).hexdigest()==digest
                expect(page.locator("#status")).to_contain_text("Exported")
                page.locator("#file").set_input_files({"name":"test.csv","mimeType":"text/csv","buffer":b"id,amount\n001,2\n002,3\n"})
                page.fill("#table-name","test_data")
                page.check("#infer")
                page.get_by_role("button",name="Import dataset").click()
                expect(page.locator("#status")).to_have_text("Query completed.")
                expect(page.locator("#result tbody tr")).to_have_count(2)
                page.fill("#sql","SELECT sum(amount) AS total FROM test_data;")
                page.click("#run")
                expect(page.locator("#result tbody td")).to_have_text("5")
                page.fill("#query-name","total");page.click("#save")
                expect(page.locator("#status")).to_have_text("Saved query.")
                page.reload();expect(page.locator("#status")).to_have_text("Ready.")
                page.get_by_role("button",name="total",exact=True).click()
                expect(page.locator("#result tbody td")).to_have_text("5")
                assert not errors,errors
                browser.close()
                print("Browser import, join, profile, ZIP integrity and query persistence passed.")
        finally:server.shutdown();thread.join()

if __name__=="__main__":main()
