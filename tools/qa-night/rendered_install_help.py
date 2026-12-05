#!/usr/bin/env python3
"""Check the permanent install guide and role tutorial with offline fake authentication."""
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from rendered_login import bind_original_page,MOCK_SDK,FAKE_SITE,FAKE_ORIGIN
from urllib.parse import urlsplit
import argparse
ap=argparse.ArgumentParser()
ap.add_argument("--index",required=True,type=Path)
ap.add_argument("--guide",required=True,type=Path)
ap.add_argument("--browser",required=True)
ap.add_argument("--assets",required=True,type=Path)
a=ap.parse_args()
index=bind_original_page(a.index.read_text())
guide=a.guide.read_text()
errors=[]
def route(r):
    u=urlsplit(r.request.url)
    if f'{u.scheme}://{u.netloc}'!=FAKE_ORIGIN:
        return r.abort()
    routes={"/Test-Bereich/":("text/html",index),"/Test-Bereich/hilfe-installation.html":("text/html",guide),
    "/Test-Bereich/qa-in-memory-sdk.js":("application/javascript",MOCK_SDK)}
    if 'gc-install-hint.' in u.path:
        f=a.assets/u.path.split('/')[-1]
        routes[u.path]=('text/css' if f.suffix=='.css' else 'application/javascript',f.read_text())
    t=routes.get(u.path)
    if t:
        return r.fulfill(status=200,content_type=t[0]+'; charset=utf-8',body=t[1])
    return r.fulfill(status=404,body="")
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path=a.browser,args=['--no-sandbox'])
    p=b.new_page(viewport={'width':320,'height':768},is_mobile=True,has_touch=True,user_agent=pw.devices['iPhone 13']['user_agent'],service_workers='block')
    p.on('pageerror',lambda e: errors.append(str(e)))
    p.route('**/*',route)
    p.goto(FAKE_SITE,wait_until='domcontentloaded')
    expect(p.locator('#gcInstallHint')).to_be_visible()
    p.locator('#gcInstallDismiss').click()
    expect(p.locator('#gcInstallHint')).to_be_hidden()
    p.get_by_role('link',name='Hilfe zur App-Installation').click()
    expect(p.get_by_role('heading',name='GleisCampus als Web-App installieren')).to_be_visible()
    p.get_by_role('link',name='Android',exact=True).click()
    expect(p).to_have_url(FAKE_SITE+'hilfe-installation.html#android')
    assert p.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    p.get_by_role('link',name='← Zum Test-Bereich',exact=True).click()
    expect(p.locator('#gcInstallHint')).to_be_hidden()
    p.locator('#loginEmail').fill('learn@campus-smoke.invalid')
    p.locator('#loginPassword').fill('only-a-mock-password')
    p.locator('#loginPassword').press('Enter')
    expect(p.locator('#learningHub')).to_be_visible()
    p.locator('#menuBtn').click()
    p.locator('.sidebar-link[data-page=tutorial]').click()
    expect(p.get_by_role('heading',name='Nächster Lernschritt und Meine Aufgaben')).to_be_visible()
    expect(p.get_by_role('heading',name='Signalprüfung, Wiederholung und Statistik')).to_be_visible()
    expect(p.get_by_role('heading',name='Offene Abgaben filtern')).to_have_count(0)
    p.get_by_role('link',name='iPhone oder iPad').click()
    expect(p).to_have_url(FAKE_SITE+'hilfe-installation.html#iphone')
    assert not errors,errors
    print('PASS 320px iPhone emulation: persistent help after dismiss, labelled links, back path, learner tutorial, iPhone and Android anchors, no overflow or JS errors; mock only')
    b.close()
