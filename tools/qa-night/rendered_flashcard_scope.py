#!/usr/bin/env python3
"""Verify flashcard state is scoped to the signed-in account using only synthetic offline fixtures."""
import argparse
import hashlib
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright
from rendered_course_search import MOCK
from rendered_login import FAKE_ORIGIN, FAKE_SITE, bind_original_page


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", required=True, type=Path)
    parser.add_argument("--assets", required=True, type=Path)
    parser.add_argument("--browser", required=True, type=Path)
    parser.add_argument("--expected-sha")
    args = parser.parse_args()
    html = args.html.read_bytes()
    sha = hashlib.sha1(b"blob " + str(len(html)).encode() + b"\0" + html).hexdigest()
    if args.expected_sha:
        assert sha == args.expected_sha, (sha, args.expected_sha)
    bound = bind_original_page(html.decode("utf-8"))
    assets = {"/Test-Bereich/assets/" + n: (mime, (args.assets / n).read_bytes())
              for n, mime in [("gc-install-hint.js", "application/javascript"),
                              ("gc-install-hint.css", "text/css")]}
    blocked, errors = [], []
    mock = MOCK
    def inject(anchor, extra):
        nonlocal mock
        assert mock.count(anchor) == 1, anchor
        mock = mock.replace(anchor, extra)

    anchor = '    if(name==="courses")return managed();'
    inject(anchor, anchor + """
    if(name==="flashcard_sets" && active())return [{
      id:uuid(active().id===userA.id?71:72),user_id:active().id,title:active().id===userA.id?"Nur Trainer A":"Nur Trainer B"
    }];
    if(name==="flashcards" && active())return [{
      id:uuid(active().id===userA.id?81:82),set_id:uuid(active().id===userA.id?71:72),
      question:active().id===userA.id?"Nur Frage A":"Nur Frage B",answer:"Fiktive Antwort"
    }];
    if(name==="shared_flashcard_sets" && active()?.id===userA.id)return [{
      id:uuid(91),recipient_email:userA.email,status:"pending",
      sender_email:"sender@campus-smoke.invalid",set_data:{title:"Nur Freigabe A"}
    }];
""")
    anchor = "  let listen = null;"
    inject(anchor, anchor + """
  const held=new Map();
  window.qaHoldReply=name=>held.set(name,{reserved:true});
  window.qaIsHeld=name=>typeof held.get(name)?.finish === "function";
  window.qaReleaseReply=name=>{const job=held.get(name);if(!job?.finish)throw Error("No held work: "+name);held.delete(name);job.finish();};
  window.qaFlashcardUpdates=[];
""")
    inject("""    chain.then=(resolve,reject)=>Promise.resolve({
      data:single ? selected[0]??null : selected,error:null,count:selected.length
    }).then(resolve,reject);""","""    if(name==="flashcard_progress")chain.upsert=row=>{window.qaFlashcardUpdates.push(row);return chain;};
    chain.then=(resolve,reject)=>{
      const packet={data:single ? selected[0]??null : selected,error:null,count:selected.length};
      const queued=held.get(name);
      if(queued?.reserved){
        const wait=new Promise(done=>held.set(name,{finish:()=>done(packet)}));
        return wait.then(resolve,reject);
      }
      return Promise.resolve(packet).then(resolve,reject);
    };""")

    def offline(route):
        req = route.request
        url = urlsplit(req.url)
        path = url.path
        if url.scheme + "://" + url.netloc != FAKE_ORIGIN or req.method != "GET":
            blocked.append((req.method, url.netloc))
            route.abort()
        elif path == "/Test-Bereich/":
            route.fulfill(status=200, content_type="text/html; charset=utf-8", body=bound)
        elif path == "/Test-Bereich/qa-in-memory-sdk.js":
            route.fulfill(status=200, content_type="application/javascript", body=mock)
        elif path in assets:
            mime, data = assets[path]
            route.fulfill(status=200, content_type=mime, body=data)
        else:
            route.fulfill(status=404, content_type="text/plain", body="Unused asset")

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=str(args.browser.resolve()), headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-background-networking"])
        ctx = browser.new_context(viewport={"width":1200,"height":900}, locale="de-DE",
            reduced_motion="reduce", service_workers="block")
        ctx.route("**/*", offline)
        page = ctx.new_page()
        page.set_default_timeout(6000)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(FAKE_SITE, wait_until="domcontentloaded")

        def login(email):
            page.locator("#loginEmail").fill(email)
            page.locator("#loginPassword").fill("only-a-mock-password")
            page.locator("#loginPassword").press("Enter")
            expect(page.locator("#appMain")).to_be_visible(timeout=5000)
            page.locator('#sidebar [data-page="flashcards"]').click()

        user_a="trainer-a@campus-smoke.invalid"
        user_b="trainer-b@campus-smoke.invalid"
        editor = page.locator("#fcEditorPanel")
        editor_title = page.locator("#fcEditorTitle")
        card_list = page.locator("#fcCardsList")
        my_sets = page.locator("#fcMySets")
        shared = page.locator("#fcSharedSets")
        question = page.locator("#fcQuestion")
        study = page.locator("#fcStudyPanel")

        def logout():
            page.locator("#logoutBtn").click()
            expect(page.locator("#loginView")).to_be_visible()

        def open_edit():
            menu=my_sets.locator("details")
            expect(menu).to_be_visible()
            if menu.get_attribute("open") is None:
                menu.locator("summary").click()
            menu.locator("button.fc-edit").click()
            expect(editor).to_be_visible()

        login(user_a)
        open_edit()
        expect(editor_title).to_contain_text("Nur Trainer A")
        expect(card_list).to_contain_text("Nur Frage A")
        expect(shared).to_contain_text("Nur Freigabe A")
        question.fill("Unfertiger Entwurf A")
        page.locator("#fcCancelEdit").click()
        open_edit()
        expect(question).to_have_value("Unfertiger Entwurf A")
        page.locator("#fcSetTitle").fill("Neuer Satz als Entwurf A")
        logout()
        expect(editor).to_be_hidden()
        expect(editor_title).to_have_text("Kartensatz bearbeiten")
        expect(card_list).to_be_empty()
        expect(shared).to_be_empty()
        expect(question).to_have_value("")
        expect(page.locator("#fcSetTitle")).to_have_value("")
        login(user_b)
        expect(my_sets).to_contain_text("Nur Trainer B")
        expect(shared).to_contain_text("Keine offenen Freigaben")
        open_edit()
        expect(editor_title).to_contain_text("Nur Trainer B")
        expect(card_list).to_contain_text("Nur Frage B")
        expect(question).to_have_value("")
        print("PASS same-account editor draft and separation after logout/login")

        logout()
        login(user_a)
        page.evaluate("qaHoldReply('flashcards')")
        open_edit()
        page.wait_for_function("qaIsHeld('flashcards')")
        page.evaluate("qaHoldReply('shared_flashcard_sets')")
        page.locator('#sidebar [data-page="courses"]').click()
        page.locator('#sidebar [data-page="flashcards"]').click()
        page.wait_for_function("qaIsHeld('shared_flashcard_sets')")
        logout()
        login(user_b)
        open_edit()
        expect(card_list).to_contain_text("Nur Frage B")
        page.evaluate("qaReleaseReply('flashcards');qaReleaseReply('shared_flashcard_sets')")
        expect(editor_title).to_contain_text("Nur Trainer B")
        expect(card_list).to_contain_text("Nur Frage B")
        expect(card_list).not_to_contain_text("Nur Frage A")
        expect(shared).to_contain_text("Keine offenen Freigaben")
        expect(my_sets).to_contain_text("Nur Trainer B")
        print("PASS late editor and shared-list results cannot repopulate the new account")

        logout()
        login(user_a)
        my_sets.locator("button.fc-study").click()
        expect(study).to_be_visible()
        expect(page.locator("#fcStudyFace")).to_contain_text("Nur Frage A")
        page.locator("#fcFlip").click()
        page.evaluate("qaHoldReply('flashcard_progress')")
        page.locator("#fcKnown").click()
        page.wait_for_function("qaIsHeld('flashcard_progress')")
        page.locator("#fcStopStudy").click()
        logout()
        login(user_b)
        page.evaluate("qaReleaseReply('flashcard_progress')")
        expect(study).to_be_hidden()
        expect(page.locator("#fcStudyFace")).to_be_empty()
        assert page.evaluate("qaFlashcardUpdates.length") == 0
        my_sets.locator("button.fc-study").click()
        expect(page.locator("#fcStudyFace")).to_contain_text("Nur Frage B")
        page.locator("#fcFlip").click()
        page.locator("#fcKnown").click()
        expect(page.locator("#fcStudyFace")).to_contain_text("Geschafft")
        assert page.evaluate("qaFlashcardUpdates.length") == 1
        assert page.evaluate("qaFlashcardUpdates[0].user_id.endsWith('002')")
        print("PASS delayed study progress is not written across accounts; current-account study still works")
        ctx.close()
        browser.close()
    assert not errors, errors
    assert not blocked, blocked
    print("READ-ONLY: routed in memory. Stage blob:", sha)


if __name__ == "__main__":
    main()
