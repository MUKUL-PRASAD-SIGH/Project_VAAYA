"""Read-only UI regression test for the local rehearsal."""
from playwright.sync_api import sync_playwright
from pathlib import Path

out=Path("recording/output")
out.mkdir(exist_ok=True)
with sync_playwright() as pw:
    browser=pw.chromium.launch(channel="msedge")
    page=browser.new_page(reduced_motion="reduce")
    page.set_default_timeout(6500)
    errors=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    def visit(route):
        page.goto("http://127.0.0.1:5180"+route,wait_until="domcontentloaded")
        page.wait_for_selector(".site-header")
    visit("/")
    page.wait_for_selector(".destination-card:nth-child(4)")
    box=page.get_by_role("combobox",name="Find a destination or experience")
    box.fill("Baga")
    page.wait_for_selector("#row0")
    box.press("ArrowDown")
    box.press("Escape")
    assert not page.locator(".suggestions").count()
    page.locator("summary").first.click()
    page.get_by_label("Appearance").select_option("dark")
    assert box.input_value()=="Baga"
    page.reload(wait_until="domcontentloaded")
    assert page.evaluate("document.documentElement.dataset.theme")=="dark"
    for route in ["/","/destinations/goa","/destinations/gulmarg","/destinations/rann_of_kutch","/destinations/kaziranga","/reels?destination=goa","/missions?destination=goa","/trips","/rewards","/review","/steward","/review/missions","/review/missions/evidence","/steward/sources","/review/sources","/demo-partner"]:
        visit(route)
        if route.startswith("/reels"):
            page.locator(".films video").first.wait_for()
            page.locator(".films .actions button").nth(1).click()
            page.get_by_text("Saved only",exact=True).click()
            assert page.locator(".films article").count()==1
        if route.startswith("/destinations"):
            page.wait_for_selector(".place-card")
        if route.endswith("/goa"):
            page.wait_for_selector(".mission-card")
            page.locator(".areas button").last.click()
            assert not page.locator(".mission-card").count()
            page.locator(".areas button").first.click()
            page.wait_for_selector(".mission-card")
            page.evaluate("window.scrollTo({top:0,behavior:'instant'})")
        if route.startswith("/missions"):
            page.wait_for_selector(".mission-card")
            page.get_by_role("button",name="Recruiting",exact=True).click()
            assert page.locator(".mission-card").count()>=1
        for width in [390,1024,1280,1440]:
            page.set_viewport_size({"width":width,"height":900})
            for mode in ("system","dark","light"):
                page.evaluate("mode=>document.documentElement.dataset.theme=mode",mode)
                overflow=page.evaluate("document.documentElement.scrollWidth-innerWidth")
                if overflow>1:errors.append((route,width,mode,overflow))
                if route in ("/","/destinations/goa","/reels?destination=goa","/trips","/rewards") and width in [390,1440] and mode!="system":
                    page.screenshot(path=out/f"{route.split('?')[0].split('/')[-1] or 'home'}-{width}-{mode}.jpg")
        print(route,flush=True)
    browser.close()
    assert not errors,errors
