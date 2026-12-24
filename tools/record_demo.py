"""Exercise the visual explorer against a real local workspace."""
from pathlib import Path
import sys
import tempfile
import threading
import json
import subprocess
import zipfile
from playwright.sync_api import sync_playwright,expect

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from fieldwork.server import Server
from fieldwork.workspace import Workspace
from fieldwork.replay import verify_bundle

def main():
    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as frame_dir, Server(("127.0.0.1",0),Workspace(Path(tmp)/"db.sqlite3")) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with sync_playwright() as p:
                chrome=Path("C:/Program Files/Google/Chrome/Application/chrome.exe")
                browser=p.chromium.launch(executable_path=str(chrome) if chrome.exists() else None,headless=True)
                page=browser.new_page(viewport={"width":1440,"height":1000},accept_downloads=True)
                errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
                page.goto(f"http://127.0.0.1:{server.server_port}/")
                expect(page.locator("#status")).to_have_text("Ready.")
                frames=Path(frame_dir)
                counter=[0]
                def hold(n=8):
                    for _ in range(n):
                        page.screenshot(path=str(frames/f"{counter[0]:04d}.png"),animations="disabled")
                        counter[0]+=1
                page.click("#demo")
                expect(page.locator("#status")).to_have_text("Query completed.")
                page.select_option("#exp-table","readings")
                page.select_option("#exp-group","site_id")
                page.select_option("#exp-metric","sum")
                page.select_option("#exp-measure","solar_kwh")
                page.click("#exp-run")
                expect(page.locator("#status")).to_have_text("Query completed.")
                expect(page.locator("#result tbody tr")).to_have_count(4)
                expect(page.locator("#chart")).to_be_visible()
                expect(page.locator("#bars rect")).to_have_count(4)
                hold(12)
                hold(8)
                page.fill("#preview-search","S01")
                expect(page.locator("#result tbody tr")).to_have_count(1)
                expect(page.locator("#preview-note")).to_contain_text("1 / 4")
                hold(12)
                with page.expect_download() as dl:page.click("#csv-export")
                import csv
                with open(dl.value.path(),encoding="utf-8",newline="") as stream:
                    assert len(list(csv.reader(stream)))==5
                page.click("#preview-reset")
                expect(page.locator("#result tbody tr")).to_have_count(4)
                page.select_option("#preview-sort","1")
                page.select_option("#preview-direction","asc")
                numbers=[float(x.inner_text()) for x in page.locator("#result tbody tr td:nth-child(2)").all()]
                assert numbers==sorted(numbers)
                hold(8)
                # Literal text filters must be interpreted as values, not SQL syntax.
                page.select_option("#exp-filter","site_id")
                page.fill("#exp-value","S01")
                page.click("#exp-run")
                expect(page.locator("#result tbody tr")).to_have_count(1)
                expect(page.locator("#result tbody tr td").first).to_have_text("S01")
                hold(12)
                page.screenshot(path=str(ROOT/"docs/filtered-analysis.png"),animations="disabled")
                page.fill("#exp-value","S01' OR 1=1 --")
                page.click("#exp-run")
                expect(page.locator("#status")).to_have_text("Query completed.")
                expect(page.locator("#result tbody tr")).to_have_count(0)
                expect(page.locator("#chart")).to_be_hidden()
                page.fill("#exp-value","S01")
                page.click("#exp-run")
                expect(page.locator("#result tbody tr")).to_have_count(1)
                with page.expect_download() as csv_download:page.click("#csv-export")
                import csv
                with open(csv_download.value.path(),encoding="utf-8",newline="") as stream:
                    rows=list(csv.reader(stream))
                    assert rows[0]==["group","value"] and rows[1][0]=="S01" and len(rows)==2,rows
                expect(page.locator("#status")).to_have_text("Downloaded 1 rows.")
                page.check("#sources")
                with page.expect_download() as d:page.click("#export")
                assert verify_bundle(d.value.path(),True)["ok"]
                page.fill("#query-name","Solar_summary");page.click("#save")
                expect(page.locator("#status")).to_have_text("Saved query.")
                page.reload();expect(page.locator("#status")).to_have_text("Ready.")
                page.get_by_role("button",name="Solar_summary",exact=True).click()
                expect(page.locator("#result tbody tr")).to_have_count(1)
                page.locator("#join-panel summary").click()
                page.select_option("#join-left","readings")
                page.select_option("#join-right","sites")
                page.select_option("#join-lkey","site_id")
                page.select_option("#join-rkey","site_id")
                page.select_option("#join-lvalue","date")
                page.select_option("#join-rvalue","site")
                page.select_option("#join-limit","10")
                page.click("#join-run")
                expect(page.locator("#status")).to_have_text("Query completed.")
                expect(page.locator("#result tbody tr")).to_have_count(10)
                expect(page.locator("#result tbody tr").first).to_contain_text("Library")
                expect(page.locator("#lineage")).to_contain_text("readings")
                expect(page.locator("#lineage")).to_contain_text("sites")
                page.check("#sources")
                with page.expect_download() as d:page.click("#export")
                assert verify_bundle(d.value.path(),True)["ok"]
                page.locator("#join-panel").scroll_into_view_if_needed()
                hold(14)
                page.screenshot(path=str(ROOT/"docs/join-preview.png"),animations="disabled")
                page.select_option("#join-kind","inner")
                page.click("#join-run")
                expect(page.locator("#status")).to_have_text("Query completed.")
                hold(12)
                page.set_viewport_size({"width":390,"height":844})
                assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
                for selector in ["#infer","#sources","#sql-panel summary"]:
                    assert page.locator(selector).evaluate("(el)=>el.getBoundingClientRect().height>=24"),selector
                assert not errors,errors
                browser.close()
                base=["ffmpeg","-hide_banner","-loglevel","error","-y","-framerate","8","-i",str(frames/"%04d.png")]
                subprocess.run(base+["-vf","scale=1200:-2","-c:v","libx264","-crf","20","-pix_fmt","yuv420p","-movflags","+faststart",str(ROOT/"docs/explorer-demo.mp4")],check=True)
                subprocess.run(base+["-filter_complex","scale=1000:-2:flags=lanczos,split[a][b];[a]palettegen=max_colors=128[p];[b][p]paletteuse=dither=bayer","-loop","0",str(ROOT/"docs/explorer-demo.gif")],check=True)
                print("Recorded",counter[0],"actual browser frames.")
                print("Visual explorer, literal filtering, chart, replayable export and saved summary passed.")
        finally:server.shutdown();thread.join()
if __name__=="__main__":main()
