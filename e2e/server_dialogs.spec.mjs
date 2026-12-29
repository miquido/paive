import { expect } from "@playwright/test";
import { DIALOG_OPENED } from "../client/hooks.js";
import { add, asking, button, opening, replacing, serve } from "./answers.mjs";
import { createTask, HTTP, hold, scan, test, uniqueTitle } from "./fixtures.mjs";

// Dialogs an answer opens and closes (`update(Open(...))`, `update(Close(...))`). The contact of
// the lab is the flow of an application; what it has no use for is answered by a button a test
// adds, with an answer written as `update` writes it.
const EDITOR = "#lab-contact-editor";
const REMOVAL = "#lab-contact-removal";
const NAME = "Karen Jones";
const ANY_DIALOG = `dialog[data-${DIALOG_OPENED}]`;

const contactOf = (page) => {
  const record = page.getByRole("group", { name: "The contact" });
  return { opener: record.getByRole("button", { name: "Edit contact" }), record };
};

const editContact = async (page) => {
  await page.goto("/lab");
  const { opener, record } = contactOf(page);
  await opener.click();
  const dialog = page.getByRole("dialog", { name: "Edit the contact" });
  await expect(dialog).toBeVisible();
  return {
    dialog,
    name: dialog.getByRole("textbox", { name: "Full name" }),
    opener,
    record,
    save: dialog.getByRole("button", { name: "Save contact" }),
  };
};

test("a dialog of an answer opens modally with the focus inside, and leaves once closed", async ({
  page,
}) => {
  const { dialog, opener } = await editContact(page);
  expect(await dialog.evaluate((element) => element.matches(":modal"))).toBe(true);
  await expect(dialog.locator(":focus")).toHaveCount(1);

  await page.keyboard.press("Escape");
  await expect(page.locator(EDITOR)).toHaveCount(0);
  await expect(opener).toBeFocused();

  // asked for again, and closed by its button
  await page.keyboard.press("Enter");
  await expect(dialog).toBeVisible();
  await dialog.getByRole("button", { name: "Close" }).click();
  await expect(page.locator(EDITOR)).toHaveCount(0);
  await expect(opener).toBeFocused();
});

test("the answer which saves closes the dialog, places the view and gives the focus to the opener in it", async ({
  page,
}) => {
  const { name, record, save } = await editContact(page);
  await name.fill("Karen Smith");
  await save.click();

  await expect(page.locator(EDITOR)).toHaveCount(0);
  await expect(record).toContainText("Karen Smith");
  await expect(page.getByText("Contact saved.")).toBeVisible();
  // the opener was replaced with the view: the one of its id now
  await expect(contactOf(page).opener).toBeFocused();
});

test("a refused form keeps the dialog open, the focus on the invalid field", async ({ page }) => {
  page.tolerate(HTTP.unprocessable);
  const { dialog, name, record, save } = await editContact(page);
  await name.fill(" ");
  await save.click();

  await expect(name).toHaveAttribute("aria-invalid", "true");
  await expect(name).toBeFocused();
  await expect(dialog).toBeVisible();
  await expect(record).toContainText(NAME);

  // and is accepted when sent again
  await name.fill("Karen Brown");
  await save.click();
  await expect(page.locator(EDITOR)).toHaveCount(0);
  await expect(record).toContainText("Karen Brown");
});

test("what is not saved is counted in an opened dialog", async ({ page }) => {
  const { dialog, name } = await editContact(page);
  await name.fill("Karen Smith");
  const status = dialog.locator("[data-unsaved]");
  await expect(status).toContainText("1");
  await name.fill(NAME);
  await expect(status).not.toContainText("1");
});

test("a dialog opened from inside another gives the focus back into it", async ({ page }) => {
  const { dialog, opener } = await editContact(page);
  const remove = dialog.getByRole("button", { name: "Delete contact" });
  await remove.click();
  const removal = page.getByRole("alertdialog", { name: "Delete the contact?" });
  // the safer choice asks for the focus
  await expect(removal.getByRole("button", { name: "Cancel" })).toBeFocused();

  await page.keyboard.press("Escape");
  await expect(page.locator(REMOVAL)).toHaveCount(0);
  await expect(dialog).toBeVisible();
  await expect(remove).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(page.locator(EDITOR)).toHaveCount(0);
  await expect(opener).toBeFocused();
});

test("the confirm button of an opened dialog closes it and its answer is placed", async ({
  page,
}) => {
  const { dialog, record } = await editContact(page);
  await dialog.getByRole("button", { name: "Delete contact" }).click();
  const release = await hold(page, "**/lab/contact", "DELETE");
  const removal = page.getByRole("alertdialog", { name: "Delete the contact?" });
  await removal.getByRole("button", { exact: true, name: "Delete" }).click();

  // the button which asked is out of the page before its answer comes
  await expect(page.locator(REMOVAL)).toHaveCount(0);
  await expect(dialog).toBeVisible();
  release();
  await expect(page.locator(EDITOR)).toHaveCount(0);
  await expect(record).toHaveCount(0);
  await expect(page.getByText("Contact deleted.")).toBeVisible();
  // the opener is gone with the record
  await expect(page.locator("main")).toBeFocused();
});

test("a form saved while its dialog is closed is still answered, and the focus stays", async ({
  page,
}) => {
  const { name, record, save } = await editContact(page);
  await name.fill("Karen Smith");
  const release = await hold(page, "**/lab/contact", "POST");
  await save.click();
  await page.keyboard.press("Escape");
  await expect(page.locator(EDITOR)).toBeHidden();
  const elsewhere = button(page, "Add at the end");
  await elsewhere.focus();

  release();
  // its `Close` finds no dialog, and does nothing
  await expect(record).toContainText("Karen Smith");
  await expect(page.getByText("Contact saved.")).toBeVisible();
  await expect(elsewhere).toBeFocused();
  // the dialog waited for the answer, closed
  await expect(page.locator(EDITOR)).toHaveCount(0);
});

// the contact sent with a blank name, and the dialog closed before the answer, which `release` lets in
const refusedOnceClosed = async (page) => {
  page.tolerate(HTTP.unprocessable);
  const { name, ...rest } = await editContact(page);
  await name.fill(" ");
  await rest.dialog.getByLabel("Phone").fill("555 0199");
  const release = await hold(page, "**/lab/contact", "POST");
  await name.press("Enter");
  await page.keyboard.press("Escape");
  await expect(page.locator(EDITOR)).toBeHidden();
  return { ...rest, name, release };
};

test("a form refused once its dialog was closed opens it again, with the errors", async ({
  page,
}) => {
  const { dialog, name, opener, record, release, save } = await refusedOnceClosed(page);
  await expect(opener).toBeFocused();
  release();

  await expect(dialog).toBeVisible();
  expect(await dialog.evaluate((element) => element.matches(":modal"))).toBe(true);
  await expect(name).toHaveAttribute("aria-invalid", "true");
  await expect(dialog.getByLabel("Phone")).toHaveValue("555 0199");
  await expect(name).toBeFocused();
  await expect(record).toContainText(NAME);

  // and works as before: closed it leaves, and what is sent again is saved
  await name.fill("Karen Brown");
  await save.click();
  await expect(page.locator(EDITOR)).toHaveCount(0);
  await expect(record).toContainText("Karen Brown");
  await expect(contactOf(page).opener).toBeFocused();
});

test("a dialog opened again by a refusal gives the focus back once closed", async ({ page }) => {
  const { dialog, release } = await refusedOnceClosed(page);
  const elsewhere = button(page, "Add at the end");
  await elsewhere.focus();
  release();
  await expect(dialog).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.locator(EDITOR)).toHaveCount(0);
  await expect(elsewhere).toBeFocused();
});

test("a refusal opens its dialog above another one which was opened meanwhile", async ({
  page,
}) => {
  const { dialog, name, release } = await refusedOnceClosed(page);
  await serve(page, { other: { body: opening("other") } });
  await add(page, asking("other"));
  await button(page, "other").click();
  await expect(page.locator("#other")).toBeVisible();
  release();
  await expect(name).toBeFocused();
  await expect(page.locator("#other")).toBeVisible();
  // the one above takes Escape
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(page.locator("#other")).toBeVisible();
  await expect(page.locator("#other :focus")).toHaveCount(1);
});

test("a request which got no answer leaves the dialog closed, and out of the page", async ({
  page,
}) => {
  page.tolerateNetworkFailure();
  const { name } = await editContact(page);
  await page.route("**/lab/contact", async (route) => {
    await expect(page.locator(EDITOR)).toBeHidden();
    await route.abort();
  });
  await name.press("Enter");
  await page.keyboard.press("Escape");
  await expect(page.locator(EDITOR)).toHaveCount(0);
});

test("a dialog closed by another answer is not opened by a refusal", async ({ page }) => {
  page.tolerate(HTTP.unprocessable);
  const { name } = await editContact(page);
  await serve(page, { finish: { closes: ["lab-contact-editor"] } });
  await name.fill(" ");
  const release = await hold(page, "**/lab/contact", "POST");
  await name.press("Enter");
  await page.evaluate(() => globalThis.htmx.ajax("GET", "/answer/finish", { swap: "none" }));
  await expect(page.locator(EDITOR)).toHaveCount(0);
  const answered = page.waitForEvent("requestfinished", (request) => request.method() === "POST");
  release();
  await answered;
  await page.evaluate(() => new Promise((resolve) => setTimeout(resolve, 300)));
  await expect(page.locator(EDITOR)).toHaveCount(0);
});

// a dialog the page wrote, with a form whose answer a test gives; the server refuses it by default
const OWN = "#own";
const ownForm = (attributes = "") =>
  `<form id="own-form" hx-post="/own" hx-swap="none"><input name="title" aria-label="Title" ${attributes}></form>`;
const DIALOG = `<dialog id="own" aria-label="Own"><button type="button">First</button>${ownForm()}</dialog>`;
const pressEnter = (page) => page.getByLabel("Title").press("Enter");
const sendOwn = async (page, answer, { dialog = DIALOG, send = pressEnter } = {}) => {
  page.tolerate(HTTP.unprocessable);
  const { promise, resolve } = Promise.withResolvers();
  await page.route("**/own*", async (route) => {
    await promise;
    await route.fulfill({ contentType: "text/html", status: HTTP.unprocessable, ...answer });
  });
  await add(
    page,
    `<button type="button" command="show-modal" commandfor="own">Own</button>
     ${dialog}`,
  );
  await button(page, "Own").click();
  await send(page);
  await page.keyboard.press("Escape");
  await expect(page.locator(OWN)).toBeHidden();
  return resolve;
};

// lets the answer in, and waits for the swap which would open the dialog
const settled = async (page, release) => {
  const ended = page.evaluate(() =>
    new Promise((resolve) => {
      document.addEventListener("htmx:finally:request", resolve, { once: true });
    }).then(() => undefined),
  );
  release();
  await ended;
};

test("a dialog the page wrote is opened again by a refusal as well", async ({ page }) => {
  await page.goto("/lab");
  const release = await sendOwn(page, {
    body: replacing("own-form", ownForm('aria-invalid="true"')),
  });
  release();
  await expect(page.locator(OWN)).toBeVisible();
  await expect(page.getByLabel("Title")).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(button(page, "Own")).toBeFocused();
});

for (const { answer, name } of [
  {
    answer: { body: replacing("own-form", ownForm()), status: 200 },
    name: "an answer of success",
  },
  { answer: { body: "<p>Refused</p>" }, name: "a refusal which places nothing" },
  {
    answer: { body: replacing("elsewhere", '<p id="elsewhere">Refused</p>') },
    name: "a refusal placed elsewhere",
  },
]) {
  test(`${name} leaves a closed dialog closed`, async ({ page }) => {
    await page.goto("/lab");
    await add(page, '<p id="elsewhere">Before</p>');
    await settled(page, await sendOwn(page, answer));
    await expect(page.locator(OWN)).toBeHidden();
  });
}

const REFUSED = { body: replacing("own-form", ownForm('aria-invalid="true"')) };

test("a form refused to a button of it with a request of its own opens the dialog again", async ({
  page,
}) => {
  await page.goto("/lab");
  const release = await sendOwn(page, REFUSED, {
    dialog: DIALOG.replace(
      "</form>",
      '<button type="button" hx-post="/own" hx-swap="none">Draft</button></form>',
    ),
    send: () => button(page, "Draft").click(),
  });
  release();
  await expect(page.locator(OWN)).toBeVisible();
  await expect(page.getByLabel("Title")).toHaveAttribute("aria-invalid", "true");
});

// what is around the dialog, and how it is hidden while the form is sent
for (const { around, hide, name } of [
  {
    around: ['<div id="around">', "</div>"],
    hide: (element) => {
      element.hidden = true;
    },
    name: "a hidden tab",
  },
  {
    around: ['<details id="around" open><summary>More</summary>', "</details>"],
    hide: (element) => {
      element.open = false;
    },
    name: "a closed details",
  },
  {
    around: ['<dialog id="around" open aria-label="Around">', "</dialog>"],
    hide: (element) => {
      element.close();
    },
    name: "a closed dialog",
  },
]) {
  test(`a refusal does not open a dialog inside ${name}, and the page stays usable`, async ({
    page,
  }) => {
    await page.goto("/lab");
    const release = await sendOwn(page, REFUSED, { dialog: around.join(DIALOG) });
    await page.locator("#around").evaluate(hide);
    await settled(page, release);
    expect(await page.evaluate(() => document.querySelector("dialog:modal"))).toBeNull();
    await button(page, "Own").click({ trial: true });
  });
}

test("a refused form which only asks leaves its dialog closed", async ({ page }) => {
  await page.goto("/lab");
  const release = await sendOwn(page, REFUSED, { dialog: DIALOG.replace("hx-post", "hx-get") });
  await settled(page, release);
  await expect(page.locator(OWN)).toBeHidden();
});

test("a refusal does not make a dialog modal which was not", async ({ page }) => {
  await page.goto("/lab");
  const release = await sendOwn(page, REFUSED, {
    send: async () => {
      await page.locator(OWN).evaluate((dialog) => {
        dialog.close();
        dialog.show();
      });
      await pressEnter(page);
      await page.locator(OWN).evaluate((dialog) => dialog.close());
    },
  });
  await settled(page, release);
  await expect(page.locator(OWN)).toBeHidden();
});

// the toast of a refusal, as the library writes it
const alertOf = (page) =>
  page.evaluate(async () => (await fetch("/lab/refuse", { method: "POST" })).text());

test("a toast sent with a late refusal is shown over the dialog it opens", async ({ page }) => {
  await page.goto("/lab");
  page.tolerate(HTTP.unprocessable);
  const toast = await alertOf(page);
  const release = await sendOwn(page, {
    body: `${replacing("own-form", ownForm('aria-invalid="true"'))}${toast}`,
  });
  // every alert put in the page, with the place it was put in
  await page.evaluate(() => {
    globalThis.alerts = [];
    new MutationObserver((records) => {
      for (const node of records.flatMap(({ addedNodes }) => [...addedNodes])) {
        if (node instanceof Element && node.matches("[role=alert]")) {
          globalThis.alerts.push(node.closest("dialog")?.id);
        }
      }
    }).observe(document.body, { childList: true, subtree: true });
  });
  release();
  const shown = page.locator(OWN).getByRole("alert");
  await expect(shown).toBeVisible();
  await expect(page.getByLabel("Title")).toBeFocused();
  // the last time it was put in the page is the one it is announced by
  await expect.poll(() => page.evaluate(() => globalThis.alerts.at(-1))).toBe("own");
  await shown.getByRole("button", { name: "Dismiss" }).click();
  await expect(page.locator("[data-toast]")).toHaveCount(0);
  await expect(page.locator(OWN)).toBeVisible();
});

test("a refusal which is a toast alone leaves a closed dialog closed", async ({ page }) => {
  await page.goto("/lab");
  page.tolerate(HTTP.unprocessable);
  await settled(page, await sendOwn(page, { body: await alertOf(page) }));
  await expect(page.locator("[data-toast]")).toBeVisible();
  await expect(page.locator(OWN)).toBeHidden();
});

test("a refusal does not open the dialog of a page which was left by a morph", async ({ page }) => {
  await page.goto("/lab");
  const release = await sendOwn(page, { body: replacing("own-form", ownForm()) });
  // the next page has a dialog of the id too, which the morph keeps as the same element
  await page.evaluate(async () => {
    const same = document.querySelector("#own");
    await globalThis.htmx.swap({
      swap: "innerMorph",
      target: document.body,
      text: document.body.innerHTML,
    });
    if (document.querySelector("#own") !== same) {
      throw new Error("the dialog was replaced");
    }
  });
  await settled(page, release);
  await expect(page.locator(OWN)).toBeHidden();
});

test("the buttons of a popover and a menu say closed once a dialog opens over them", async ({
  page,
}) => {
  await page.goto("/lab");
  await serve(page, { open: { body: opening("over") } });
  await add(
    page,
    `<button type="button" popovertarget="panel" aria-expanded="false">Panel</button>
     <div id="panel" popover data-popover="start" role="dialog" aria-label="Panel">Text</div>
     <button type="button" command="toggle-popover" commandfor="list" aria-haspopup="menu"
       aria-expanded="false">List</button>
     <div id="list" popover data-menu="start" role="menu"><button role="menuitem">One</button></div>`,
  );
  for (const name of ["Panel", "List"]) {
    const opener = button(page, name);
    await opener.click();
    await expect(opener).toHaveAttribute("aria-expanded", "true");
    await page.evaluate(() => globalThis.htmx.ajax("GET", "/answer/open", { swap: "none" }));
    await expect(page.locator("#over")).toBeVisible();
    await expect(page.locator(":popover-open")).toHaveCount(0);
    await expect(opener).toHaveAttribute("aria-expanded", "false");
    await page.keyboard.press("Escape");
    await expect(page.locator("#over")).toHaveCount(0);
  }
});

test("the focus an answer to a closed dialog takes with it goes to what replaced it", async ({
  page,
}) => {
  await page.goto("/lab");
  await serve(page, {
    open: { body: opening("form", asking("save")) },
    save: { body: replacing("view", `<div id="view">${asking("other")}</div>`), closes: ["form"] },
  });
  await add(page, `<div id="view">${asking("open")}</div>`);
  await button(page, "open").click();
  const release = await hold(page, "**/answer/save", "GET");
  await button(page, "save").click();
  await page.keyboard.press("Escape");
  await expect(button(page, "open")).toBeFocused();
  release();
  await expect(button(page, "other")).toBeFocused();
});

test("a second dialog of the same id takes the place of the first, and the focus goes back outside", async ({
  page,
}) => {
  await page.goto("/lab");
  await serve(page, {
    first: { body: opening("twice", asking("second")) },
    second: { body: opening("twice", "<p>The second one</p>") },
  });
  await add(page, asking("first"));
  await button(page, "first").click();
  await button(page, "second").click();

  await expect(page.getByText("The second one")).toBeVisible();
  await expect(page.locator("#twice")).toHaveCount(1);
  await expect(page.locator("#twice :focus")).toHaveCount(1);
  await page.keyboard.press("Escape");
  await expect(page.locator(ANY_DIALOG)).toHaveCount(0);
  await expect(button(page, "first")).toBeFocused();
});

test("the focus of the first of two dialogs of an id survives an opener which was disabled", async ({
  page,
}) => {
  await page.goto("/lab");
  await serve(page, {
    first: { body: opening("twice", asking("second", 'hx-disable="this"')) },
    second: { body: opening("twice") },
  });
  await add(page, asking("first", 'hx-disable="this"'));
  await button(page, "first").click();
  await button(page, "second").click();
  await expect(button(page, "second")).toHaveCount(0);
  await expect(page.locator("#twice")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(button(page, "first")).toBeFocused();
});

test("a dialog replaced by an answer to something else of the page keeps its opener", async ({
  page,
}) => {
  await page.goto("/lab");
  await serve(page, {
    first: { body: opening("twice") },
    news: { body: opening("twice", "<p>News</p>") },
  });
  await add(page, asking("first", 'hx-disable="this"') + asking("news"));
  await button(page, "first").click();
  await expect(page.locator("#twice")).toBeVisible();
  // as a poll behind the dialog would ask
  await page.getByText("news", { exact: true }).evaluate((element) => element.click());
  await expect(page.getByText("News", { exact: true })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.locator("#twice")).toHaveCount(0);
  await expect(button(page, "first")).toBeFocused();
});

test("the next step of a dialog closes the one before, and gives the focus to what opened it", async ({
  page,
}) => {
  await page.goto("/lab");
  const seen = page.evaluate(
    () => new Promise((resolve) => document.addEventListener("steps:changed", resolve)),
  );
  await serve(page, {
    one: { body: opening("one", asking("two")) },
    two: { body: opening("two"), closes: ["one"], events: { "steps:changed": {} } },
  });
  await add(page, asking("one"));
  await button(page, "one").click();
  await button(page, "two").click();
  await expect(page.locator("#two")).toBeVisible();
  await expect(page.locator("#one")).toHaveCount(0);
  await seen;
  await expect(page.locator("#two :focus")).toHaveCount(1);
  await page.keyboard.press("Escape");
  await expect(button(page, "one")).toBeFocused();
});

test("an opener disabled while its request runs gets the focus back", async ({ page }) => {
  await page.goto("/lab");
  await serve(page, { open: { body: opening("held") } });
  await add(page, asking("open", 'hx-disable="this"'));
  // held back until the browser took the focus off the disabled button
  const release = await hold(page, "**/answer/open", "GET");
  await button(page, "open").click();
  await expect(page.locator("body")).toBeFocused();
  release();
  await expect(page.locator("#held")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(button(page, "open")).toBeFocused();
});

test("an opener replaced by the same answer is found by its id, else the main has the focus", async ({
  page,
}) => {
  await page.goto("/lab");
  const named = asking("named", 'id="named"');
  await serve(page, {
    named: { body: replacing("named", named) + opening("held") },
    unnamed: { body: replacing("around", "<p>Replaced</p>") + opening("held") },
  });
  await add(page, `${named}<div id="around">${asking("unnamed")}</div>`);

  for (const [name, goes] of [
    ["named", page.locator("#named")],
    ["unnamed", page.locator("main")],
  ]) {
    await button(page, name).click();
    await expect(page.locator("#held")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.locator("#held")).toHaveCount(0);
    await expect(goes).toBeFocused();
  }
});

test("a dialog opened by an entry of a menu gives the focus to the button of the menu", async ({
  page,
}) => {
  const title = uniqueTitle("Menu dialog");
  await createTask(page, title);
  await page.goto(`/tasks?q=${encodeURIComponent(title)}`);
  await page.route("**/tasks/*/done", (route) =>
    route.fulfill({
      body: opening("held"),
      contentType: "text/html",
      headers: { "HX-Reswap": "none" },
    }),
  );
  const more = page.getByRole("button", { name: `More actions for ${title}` });
  await more.click();
  await page.getByRole("menuitem", { name: "Mark as done" }).click();
  await expect(page.locator("#held")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.locator("#held")).toHaveCount(0);
  await expect(more).toBeFocused();
});

test("an invalid field of an opened dialog has the focus, unless another asks for it", async ({
  page,
}) => {
  await page.goto("/lab");
  const fields = '<input aria-label="Good"><input aria-label="Bad" aria-invalid="true">';
  await serve(page, {
    asked: { body: opening("held", `${fields}<input aria-label="Asks" autofocus>`) },
    invalid: { body: opening("held", fields) },
  });
  await add(page, asking("invalid") + asking("asked"));
  await button(page, "invalid").click();
  await expect(page.getByRole("textbox", { name: "Bad" })).toBeFocused();
  await page.keyboard.press("Escape");
  await button(page, "asked").click();
  await expect(page.getByRole("textbox", { name: "Asks" })).toBeFocused();
});

test("a dialog the page wrote is closed by an answer, stays in the page and opens again", async ({
  page,
}) => {
  await page.goto(await createTask(page, uniqueTitle("Written dialog")));
  const opener = button(page, "Attachments");
  await opener.click();
  const dialog = page.getByRole("dialog", { name: "Attachments" });
  await expect(dialog).toBeVisible();
  const id = await dialog.getAttribute("id");
  await serve(page, { finish: { closes: ["nowhere", id] } });
  await add(page, asking("finish"), `#${id}`);
  await button(page, "finish").click();

  await expect(dialog).toBeHidden();
  await expect(opener).toBeFocused();
  await expect(page.locator(`#${id}`)).toHaveCount(1);
  await opener.click();
  await expect(dialog).toBeVisible();
});

test("a dialog the page wrote gives the focus to the button which replaced its own", async ({
  page,
}) => {
  await page.goto("/lab");
  const opener =
    '<button type="button" id="row" command="show-modal" commandfor="kept">Row</button>';
  await serve(page, { save: { body: replacing("row", opener), closes: ["kept"] } });
  await add(page, `${opener}<dialog id="kept" aria-label="kept">${asking("save")}</dialog>`);
  await button(page, "Row").click();
  await button(page, "save").click();
  await expect(page.locator("#kept")).toBeHidden();
  await expect(page.locator("#row")).toBeFocused();
});

test("the answer to a dialog of a page which was left is not placed in the next one", async ({
  page,
}) => {
  await page.goto("/lab");
  await serve(page, {
    late: { body: opening("late") },
    open: { body: opening("held", asking("late")) },
  });
  await add(page, asking("open"));
  await button(page, "open").click();
  const release = await hold(page, "**/answer/late", "GET");
  await button(page, "late").click();
  await page.evaluate(() =>
    globalThis.htmx.ajax("GET", "/tasks", { swap: "outerSync", target: "body" }),
  );
  await expect(page.locator("#held")).toHaveCount(0);
  const answered = page.waitForEvent("requestfinished", (request) =>
    request.url().endsWith("/answer/late"),
  );
  release();
  await answered;
  // time for the swap which would place it
  await page.evaluate(() => new Promise((resolve) => setTimeout(resolve, 300)));
  await expect(page.locator(ANY_DIALOG)).toHaveCount(0);
});

test("closing a dialog which is not there or not open does nothing", async ({ page }) => {
  await page.goto(await createTask(page, uniqueTitle("Closed dialog")));
  const id = await button(page, "Attachments").getAttribute("commandfor");
  await serve(page, { finish: { closes: ["nowhere", "main", id], events: { finished: {} } } });
  await add(page, asking("finish"));
  const finished = page.evaluate(
    () => new Promise((resolve) => document.addEventListener("finished", resolve)),
  );
  await button(page, "finish").click();
  await finished;
  await expect(button(page, "finish")).toBeFocused();
  await expect(page.locator(`#${id}`)).toHaveCount(1);
});

test("a dialog which leaves is cleaned up: its stream ends and nothing of it asks again", async ({
  page,
}) => {
  page.tolerateNetworkFailure();
  await page.goto("/lab");
  await page.evaluate(() => {
    globalThis.pvCleaned = [];
    document.addEventListener("htmx:before:cleanup", (event) => {
      globalThis.pvCleaned.push(event.target.id);
    });
    document.addEventListener("htmx:sse:close", (event) => {
      globalThis.pvCleaned.push(`stream ${event.detail.reason}`);
    });
  });
  let polls = 0;
  await serve(page, {
    open: {
      body: opening(
        "held",
        [
          '<p id="poll" hx-get="/answer/poll" hx-trigger="every 50ms"></p>',
          '<p id="stream" hx-sse:connect="/lab/trace/events"></p>',
        ].join(""),
      ),
    },
    get poll() {
      polls += 1;
      return {};
    },
  });
  await add(page, asking("open"));
  const streamed = page.waitForResponse((response) => response.url().includes("/trace/events"));
  await button(page, "open").click();
  await streamed;
  await expect.poll(() => polls).toBeGreaterThan(1);
  await page.keyboard.press("Escape");
  await expect(page.locator("#held")).toHaveCount(0);

  const cleaned = await page.evaluate(() => globalThis.pvCleaned);
  expect(cleaned).toEqual(expect.arrayContaining(["poll", "stream", "stream cleanup"]));
  // the request which ran while it closed at most
  const after = polls;
  await page.evaluate(() => new Promise((resolve) => setTimeout(resolve, 300)));
  expect(polls).toBeLessThanOrEqual(after + 1);
});

test("a swap which is cancelled leaves the dialog of the id open", async ({ page }) => {
  await page.goto("/lab");
  await serve(page, {
    first: { body: opening("twice", asking("second")) },
    second: { body: opening("twice", "<p>The second one</p>") },
  });
  await add(page, asking("first"));
  await button(page, "first").click();
  await expect(page.locator("#twice")).toBeVisible();
  const cancelled = page.evaluate(
    () =>
      new Promise((resolve) => {
        document.addEventListener("htmx:before:swap", (event) => event.preventDefault());
        document.addEventListener("htmx:finally:request", resolve);
      }),
  );
  await button(page, "second").click();
  await cancelled;
  await expect(page.getByText("The second one")).toHaveCount(0);
  await expect(button(page, "second")).toBeFocused();
});

test("a page left with an opened dialog comes back usable", async ({ page }) => {
  // the stream of the lab is cut off as the page is left
  page.tolerateNetworkFailure();
  const { dialog, opener } = await editContact(page);
  await page.goto("/tasks");
  await page.goBack();
  await expect(opener).toBeVisible();
  // the browsers of the tests keep no page as it was left, so it is a fresh one, without the dialog
  await expect(page.locator(EDITOR)).toHaveCount(0);
  await opener.click();
  await expect(dialog).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.locator(EDITOR)).toHaveCount(0);
  await expect(opener).toBeFocused();
});

test("an opened dialog has no accessibility violation", async ({ page }) => {
  const { dialog } = await editContact(page);
  expect(await scan(page)).toEqual([]);
  await dialog.getByRole("button", { name: "Delete contact" }).click();
  await expect(page.locator(REMOVAL)).toBeVisible();
  expect(await scan(page)).toEqual([]);
});

// holds each fade of an opened dialog or its backdrop where it begins
const holdFades = (page) =>
  page.evaluate((selector) => {
    document.addEventListener(
      "transitionrun",
      (event) => {
        if (event.target.matches(selector)) {
          for (const animation of event.target.getAnimations({ subtree: true })) {
            animation.pause();
          }
        }
      },
      true,
    );
  }, ANY_DIALOG);
const endFades = (locator) =>
  locator.evaluate((element) => {
    for (const animation of element.getAnimations({ subtree: true })) {
      animation.finish();
    }
  });
const fading = (locator) =>
  locator.evaluate((element) => element.getAnimations({ subtree: true }).length);

test.describe("with motion", () => {
  test.use({ contextOptions: { reducedMotion: "no-preference" } });

  test("a closed dialog leaves the page after its fade", async ({ browserName, page }) => {
    const { opener } = await editContact(page);
    const dialog = page.locator(EDITOR);
    await expect.poll(() => fading(dialog)).toBe(0);
    await holdFades(page);
    await page.keyboard.press("Escape");
    // the focus does not wait for the fade
    await expect(opener).toBeFocused();
    if (browserName === "chromium") {
      await expect.poll(() => fading(dialog)).toBeGreaterThan(0);
      expect(await dialog.evaluate((element) => element.open)).toBe(false);
      await endFades(dialog);
    }
    await expect(dialog).toHaveCount(0);
  });

  test("a dialog opened again while it fades stays, and leaves when closed again", async ({
    browserName,
    page,
  }) => {
    test.skip(browserName !== "chromium", "WebKit closes a dialog at once");
    await editContact(page);
    const dialog = page.locator(EDITOR);
    await expect.poll(() => fading(dialog)).toBe(0);
    await holdFades(page);
    await page.keyboard.press("Escape");
    await expect.poll(() => fading(dialog)).toBeGreaterThan(0);
    await dialog.evaluate((element) => element.showModal());
    await expect.poll(() => fading(dialog)).toBeGreaterThan(0);
    await endFades(dialog);
    await expect.poll(() => fading(dialog)).toBe(0);
    await expect(dialog).toBeVisible();
    await page.keyboard.press("Escape");
    await expect.poll(() => fading(dialog)).toBeGreaterThan(0);
    await endFades(dialog);
    await expect(dialog).toHaveCount(0);
  });

  test("a dialog asked for again while it fades is the new one alone", async ({ page }) => {
    const { opener } = await editContact(page);
    const dialog = page.locator(EDITOR);
    await expect.poll(() => fading(dialog)).toBe(0);
    await holdFades(page);
    await page.keyboard.press("Escape");
    await opener.click();
    await expect(dialog).toHaveCount(1);
    await expect.poll(() => dialog.evaluate((element) => element.open)).toBe(true);
  });
});

test.describe("with motion, while an animation of a dialog goes on", () => {
  test.use({ contextOptions: { reducedMotion: "no-preference" } });

  test("a dialog whose own animation holds its end leaves the page once that is done", async ({
    page,
  }) => {
    const { dialog, opener } = await editContact(page);
    await dialog.evaluate((element) => {
      element.animate([{ opacity: 0.5 }], { duration: 50, fill: "forwards" });
    });
    await page.keyboard.press("Escape");
    await expect(page.locator(EDITOR)).toHaveCount(0);
    await expect(opener).toBeFocused();
  });

  test("the next step closed while the one before still fades gives the focus to the opener", async ({
    browserName,
    page,
  }) => {
    const { opener } = await editContact(page);
    await serve(page, { two: { body: opening("two"), closes: [EDITOR.slice(1)] } });
    await add(page, asking("two"), EDITOR);
    const first = page.locator(EDITOR);
    await expect.poll(() => fading(first)).toBe(0);
    await holdFades(page);
    await button(page, "two").click();
    await expect(page.locator("#two :focus")).toHaveCount(1);
    // the first is still in the page, closed, where its closing fades
    await expect(page.locator(`${EDITOR}[open]`)).toHaveCount(0);
    await expect(first).toHaveCount(browserName === "webkit" ? 0 : 1);
    await page.keyboard.press("Escape");
    await expect(page.locator("#two")).toHaveCount(0);
    await expect(opener).toBeFocused();
  });
});
