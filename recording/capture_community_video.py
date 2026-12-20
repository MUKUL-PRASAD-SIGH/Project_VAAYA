from pathlib import Path
from playwright.sync_api import sync_playwright
out=Path("recording/output")
out.mkdir(exist_ok=True)
base="http://127.0.0.1:5180"
with sync_playwright() as p:
    browser=p.chromium.launch(channel="msedge")
    page=browser.new_page(viewport={"width":1440,"height":900},reduced_motion="reduce")
    page.set_default_timeout(15000)
    page.goto(base+"/",wait_until="domcontentloaded")
    if page.get_by_role("button",name="Continue as guest").count():
        page.get_by_role("button",name="Continue as guest").click()
    page.locator("#destinations").wait_for()
    def shot(name, selector):
        page.locator(selector).first.scroll_into_view_if_needed()
        page.wait_for_timeout(700)
        page.screenshot(path=str(out/(name+".jpg")),quality=92)
        print("captured",name,flush=True)
    shot("opening","main")
    shot("guides","#destinations")
    for key in ["gulmarg","kaziranga","rann_of_kutch","goa"]:
        page.goto(base+"/destinations/"+key,wait_until="domcontentloaded")
        page.locator("#places h3").first.wait_for()
        shot(key,"main")
    page.goto(base+"/destinations/goa",wait_until="domcontentloaded")
    page.locator("#places h3").first.wait_for()
    shot("zones","#zones")
    shot("reels","#reels")
    shot("report","#community")
    page.locator("#missions").scroll_into_view_if_needed()
    shot("mission","#missions")
    page.goto(base+"/rewards",wait_until="domcontentloaded")
    page.locator(".wallet-overview").wait_for()
    shot("wallet",".wallet-overview")
    page.goto(base+"/destinations/goa#impact-preview",wait_until="domcontentloaded")
    page.locator("#impact-preview").wait_for()
    shot("impact","#impact-preview")
    page.goto(base+"/trips",wait_until="domcontentloaded")
    page.wait_for_timeout(1500)
    shot("trip",".trip-controls")
    browser.close()


