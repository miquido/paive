import { expect } from "@playwright/test";
import { guard, HTTP, scan, TITLE, test } from "./fixtures.mjs";

const SECOND = 1000;
const FIRST = 0;
const SECOND_OPTION = 1;
const TEAMS = 4;
const FRUITS = 3;
const TOLERANCE = 4;
const FORM = "/tasks/new";
const SUGGEST = "/tasks/assignees";
const NEEDS_VALUE = /Enter a value/u;
const SAVED_TITLE = "Compare the keys";
const ANY_VALUE = /./u;

const asText = ([name, value]) => `${name}=${value}`;
const byText = (first, second) => asText(first).localeCompare(asText(second));

const assignee = (page) => page.getByRole("combobox", { name: "Assignee" });
const team = (page) => page.getByRole("combobox", { name: "Team" });
const labels = (page) => page.getByRole("combobox", { name: "Labels" });
const options = (page, field) => page.getByRole("listbox", { name: field }).getByRole("option");
const chips = (page) => page.getByRole("list", { name: "Labels" }).getByRole("listitem");
const chosen = (page, id) => page.locator(`#${id}-native`).evaluate((select) => select.value);
const chosenAll = (page, id) =>
  page
    .locator(`#${id}-native`)
    .evaluate((select) => [...select.selectedOptions].map((option) => option.value));
const status = (page, id) => page.locator(`#${id}-list ~ [role=status]`);
const VALIDATE_TEAM = "/tasks/validate-team";

/** Chooses a team by the pointer and waits for the live check which replaces the field. */
const chooseTeam = async (page, name) => {
  await team(page).click();
  await Promise.all([
    page.waitForResponse((response) => response.url().includes(VALIDATE_TEAM)),
    options(page, "Team").filter({ hasText: name }).click(),
  ]);
  await expect(team(page)).toHaveValue(name);
};

/** Opens the team list from the keyboard and walks it, the focus staying in the input. */
const walkTeams = async (page, input) => {
  await expect(input).toHaveAttribute("aria-expanded", "false");
  await expect(input).toHaveAttribute("aria-autocomplete", "list");
  await expect(input).toHaveAttribute("aria-controls", "pv-team-list");
  // the native control is replaced, and only the visible one is labelled and found by its id
  await expect(page.locator("#pv-team-native")).toBeHidden();
  await expect(input).toHaveAttribute("id", "pv-team");

  await input.focus();
  await page.keyboard.press("ArrowDown");
  await expect(input).toHaveAttribute("aria-expanded", "true");
  await expect(options(page, "Team")).toHaveCount(TEAMS);
  // the focus never leaves the input: the option is reached by the id it names
  const first = options(page, "Team").nth(FIRST);
  await expect(input).toHaveAttribute(
    "aria-activedescendant",
    (await first.getAttribute("id")) ?? "",
  );
  await expect(first).toHaveAttribute("data-active", "");
  await page.keyboard.press("ArrowDown");
  await expect(options(page, "Team").nth(SECOND_OPTION)).toHaveAttribute("data-active", "");
  await page.keyboard.press("ArrowUp");
  await page.keyboard.press("ArrowUp");
  // the keys wrap
  await expect(options(page, "Team").last()).toHaveAttribute("data-active", "");
  await expect(input).toBeFocused();
};

test("a combobox is the WAI-ARIA combobox: the keys open, move, choose and clear", async ({
  page,
}) => {
  await page.goto(FORM);
  const input = team(page);
  await walkTeams(page, input);

  // the team is checked live: the answer replaces the field, and the next key goes to the new one
  await Promise.all([
    page.waitForResponse((response) => response.url().includes(VALIDATE_TEAM)),
    page.keyboard.press("Enter"),
  ]);
  await expect(input).toHaveValue("Docs");
  await expect(input).toBeFocused();
  await expect(input).toHaveAttribute("aria-expanded", "false");
  expect(await chosen(page, "pv-team")).toBe("Docs");
  // the form was not sent by that Enter
  await expect(page).toHaveURL(FORM);

  // Escape closes, and then clears
  await page.keyboard.press("ArrowDown");
  await expect(input).toHaveAttribute("aria-expanded", "true");
  await expect(options(page, "Team").filter({ hasText: "Docs" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await page.keyboard.press("Escape");
  await expect(input).toHaveAttribute("aria-expanded", "false");
  await expect(input).toHaveValue("Docs");
  await page.keyboard.press("Escape");
  await expect(input).toHaveValue("");
  expect(await chosen(page, "pv-team")).toBe("");
});

test("the list sits right under the input, as wide as it is", async ({ page }) => {
  await page.goto(FORM);
  const input = team(page);
  await input.focus();
  await page.keyboard.press("ArrowDown");
  await expect(options(page, "Team")).toHaveCount(TEAMS);
  const box = await input.boundingBox();
  const list = await page.locator("#pv-team-list").boundingBox();
  expect(Math.abs(list.y - (box.y + box.height))).toBeLessThanOrEqual(TOLERANCE);
  expect(Math.abs(list.x - box.x)).toBeLessThanOrEqual(TOLERANCE);
  expect(list.width).toBeGreaterThanOrEqual(box.width - TOLERANCE);
});

test("the typing filters the options, Home and End move in the text", async ({ page }) => {
  await page.goto(FORM);
  const input = team(page);
  await input.click();
  await input.pressSequentially("sup");
  await expect(options(page, "Team")).toHaveText(["Support"]);
  // Home and End are the text's own: the keys of the list leave them alone
  await page.evaluate(() => {
    globalThis.pressed = [];
    document.addEventListener("keydown", (event) => {
      globalThis.pressed.push([event.key, event.defaultPrevented]);
    });
  });
  await page.keyboard.press("Home");
  await page.keyboard.press("End");
  expect(await page.evaluate(() => globalThis.pressed)).toEqual([
    ["Home", false],
    ["End", false],
  ]);
  await expect(input).toHaveAttribute("aria-expanded", "true");
  await input.pressSequentially("zzz");
  await expect(page.getByRole("listbox", { name: "Team" })).toContainText("No results");
  await expect(status(page, "pv-team")).toHaveText("No results");
  // leaving it puts back the value chosen, which was nothing
  await page.keyboard.press("Tab");
  await expect(input).toHaveValue("");
  await expect(page.getByRole("listbox", { name: "Team" })).toBeHidden();
});

test("a click chooses, and a click away closes the list and puts the value back", async ({
  page,
}) => {
  await page.goto(FORM);
  const input = team(page);
  await input.click();
  await expect(options(page, "Team")).toHaveCount(TEAMS);
  // the team is checked live: the answer replaces the field, whose new input has the focus
  await Promise.all([
    page.waitForResponse((response) => response.url().includes(VALIDATE_TEAM)),
    options(page, "Team").filter({ hasText: "Design" }).click(),
  ]);
  await expect(input).toHaveValue("Design");
  await expect(input).toBeFocused();
  expect(await chosen(page, "pv-team")).toBe("Design");

  await input.fill("xx");
  await page.getByRole("heading", { level: 1 }).click();
  await expect(input).toHaveValue("Design");
  await expect(page.getByRole("listbox", { name: "Team" })).toBeHidden();
});

test("the server suggests as the typing pauses, once, with the text as the query", async ({
  page,
}) => {
  // the clock of the page stands still until told otherwise, so the delay of the suggestions is ours
  await page.clock.install({ time: 0 });
  await page.clock.pauseAt(SECOND);
  await page.goto(FORM);
  const urls = [];
  page.on("request", (request) => {
    if (new URL(request.url()).pathname === SUGGEST) {
      urls.push(new URL(request.url()));
    }
  });

  const input = assignee(page);
  await expect(input).toHaveValue("Ada Lovelace");
  await input.click();
  // what is offered before anything is typed is the options of the page: no request for it
  await expect(options(page, "Assignee")).toHaveCount(2);
  await input.fill("");
  await input.pressSequentially("lin");
  await page.clock.runFor(SECOND / 10);
  expect(urls).toHaveLength(0);
  await page.clock.runFor(SECOND);
  await expect.poll(() => urls.length).toBe(1);
  // only the query: the form around the input is not sent with it
  expect([...urls[FIRST].searchParams]).toEqual([["query", "lin"]]);
  await expect(options(page, "Assignee")).toHaveText(["Linus Torvalds"]);
  await expect(input).toHaveAttribute("aria-expanded", "true");
  // the unnamed filter is never sent with the form
  await expect(input).not.toHaveAttribute("name");

  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  await expect(input).toHaveValue("Linus Torvalds");
  // a value which is none of the options of the page was added to the select
  expect(await chosen(page, "pv-assignee")).toBe("Linus Torvalds");

  // nothing found
  await input.fill("");
  await input.pressSequentially("zzz");
  await page.clock.runFor(SECOND);
  await expect(page.getByRole("listbox", { name: "Assignee" })).toContainText("No results");
  // the typing which did not pause was one request
  expect(urls.map((url) => url.searchParams.get("query"))).toEqual(["lin", "zzz"]);
});

test("chips are chosen, added by Enter, removed by their button and by Backspace", async ({
  page,
}) => {
  await page.goto(FORM);
  const input = labels(page);
  await expect(chips(page)).toHaveCount(0);
  await input.click();
  await expect(options(page, "Labels")).toHaveCount(TEAMS);
  await options(page, "Labels").filter({ hasText: "feature" }).click();
  await expect(chips(page)).toHaveText(["feature"]);
  await expect(input).toBeFocused();
  await expect(status(page, "pv-labels")).toHaveText("feature added");
  expect(await chosenAll(page, "pv-labels")).toEqual(["feature"]);

  // the list stays open, the chosen option in it
  await expect(options(page, "Labels")).toHaveCount(TEAMS);
  await expect(options(page, "Labels").filter({ hasText: "feature" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await page.keyboard.press("Escape");

  // a text of its own is added by Enter, which does not send the form
  await input.pressSequentially("my own label");
  await page.keyboard.press("Enter");
  await expect(chips(page)).toHaveText(["feature", "my own label"]);
  await expect(page).toHaveURL(FORM);
  expect(await chosenAll(page, "pv-labels")).toEqual(["feature", "my own label"]);
  await expect(input).toHaveValue("");

  // the text of a listed one is that one, not a second
  await input.pressSequentially("BUG");
  await page.keyboard.press("Enter");
  await expect(chips(page)).toHaveCount(TEAMS - 1);
  expect(await chosenAll(page, "pv-labels")).toEqual(["bug", "feature", "my own label"]);

  // each chip has a button named by what it removes
  await page.getByRole("button", { name: "Remove feature" }).click();
  await expect(chips(page)).toHaveText(["bug", "my own label"]);
  await expect(status(page, "pv-labels")).toHaveText("feature removed");
  await expect(input).toBeFocused();
  expect(await chosenAll(page, "pv-labels")).toEqual(["bug", "my own label"]);

  // Backspace in the empty input removes the last chip, which was added: it is gone from the select
  await page.keyboard.press("Backspace");
  await expect(chips(page)).toHaveText(["bug"]);
  await expect(page.locator("#pv-labels-native option[value='my own label']")).toHaveCount(0);
  // with text in it, Backspace edits the text
  await input.pressSequentially("ab");
  await page.keyboard.press("Backspace");
  await expect(input).toHaveValue("a");
  await expect(chips(page)).toHaveText(["bug"]);
});

test("a combobox which takes any text keeps what is typed and offers the options", async ({
  page,
}) => {
  await page.goto("/lab");
  const input = page.getByRole("combobox", { name: "Fruit" });
  // the datalist of the browser is the other list: the script takes it away
  await expect(input).not.toHaveAttribute("list");
  await expect(input).toHaveAttribute("aria-expanded", "false");
  await input.click();
  await expect(options(page, "Fruit")).toHaveCount(FRUITS);
  await input.pressSequentially("an");
  await expect(options(page, "Fruit")).toHaveText(["Banana"]);
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  await expect(input).toHaveValue("Banana");

  await input.fill("Durian");
  await page.keyboard.press("Tab");
  await expect(input).toHaveValue("Durian");
  // the text is not named: a hidden input sends it, under the name of the field
  expect(await input.evaluate((field) => field.name)).toBe("");
  const sent = page.locator("[data-combobox-part=value]").first();
  expect(await sent.evaluate((field) => [field.name, field.value])).toEqual(["fruit", "Durian"]);
});

const owner = (page) => page.getByRole("combobox", { name: "Owner" });
const saveOwner = async (page) => {
  await Promise.all([
    page.waitForResponse((response) => response.url().endsWith("/lab/owner")),
    page.getByRole("button", { name: "Save owner" }).click(),
  ]);
};
/** What the form of the owner sends: the names and the values, the text of the input included. */
const sentOwner = (page) =>
  page
    .getByRole("form", { name: "Owner" })
    .evaluate((form) => [...new FormData(form)].filter(([name]) => name === "owner"));

test("a combobox which takes any text shows the label of an option and sends its value", async ({
  page,
}) => {
  await page.goto("/lab");
  // the page was written with the value: the text shows the label, the form sends the value
  await expect(owner(page)).toHaveValue("Ada Lovelace");
  expect(await sentOwner(page)).toEqual([["owner", "usr_42"]]);

  await owner(page).click();
  await options(page, "Owner").filter({ hasText: "Grace" }).click();
  await expect(owner(page)).toHaveValue("Grace Hopper");
  expect(await sentOwner(page)).toEqual([["owner", "usr_7"]]);
  await owner(page).press("ArrowDown");
  await expect(options(page, "Owner").filter({ hasText: "Grace" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await page.keyboard.press("Escape");

  // the answer is the form written again with what it was sent: the label is shown again
  await saveOwner(page);
  await expect(page.getByText("Owner: usr_7")).toBeVisible();
  await expect(owner(page)).toHaveValue("Grace Hopper");
  expect(await sentOwner(page)).toEqual([["owner", "usr_7"]]);
});

test("a combobox which takes any text sends what is typed, and typing drops the option", async ({
  page,
}) => {
  await page.goto("/lab");
  await owner(page).fill("Someone else");
  expect(await sentOwner(page)).toEqual([["owner", "Someone else"]]);
  // the typing opened the list, which the click on the button would have to get past: Escape
  // closes it and keeps the text
  await expect(owner(page)).toHaveAttribute("aria-expanded", "true");
  await page.keyboard.press("Escape");
  await expect(owner(page)).toHaveAttribute("aria-expanded", "false");
  await saveOwner(page);
  await expect(page.getByText("Owner: Someone else")).toBeVisible();
  await expect(owner(page)).toHaveValue("Someone else");
  expect(await sentOwner(page)).toEqual([["owner", "Someone else"]]);

  // typing over a chosen option sends the text, not the value of the option
  await owner(page).click();
  await options(page, "Owner").filter({ hasText: "Linus" }).click();
  expect(await sentOwner(page)).toEqual([["owner", "usr_19"]]);
  await owner(page).pressSequentially("!");
  await expect(owner(page)).toHaveValue("Linus Torvalds!");
  expect(await sentOwner(page)).toEqual([["owner", "Linus Torvalds!"]]);

  // Escape clears both
  await page.keyboard.press("Escape");
  await page.keyboard.press("Escape");
  await expect(owner(page)).toHaveValue("");
  expect(await sentOwner(page)).toEqual([["owner", ""]]);
});

test("a form reset puts a combobox which takes any text back to the label of its value", async ({
  page,
}) => {
  await page.goto("/lab");
  await owner(page).fill("temporary");
  await page.getByRole("form", { name: "Owner" }).evaluate((form) => form.reset());
  await expect(owner(page)).toHaveValue("Ada Lovelace");
  expect(await sentOwner(page)).toEqual([["owner", "usr_42"]]);
});

test("typing the label of an option chooses the option, as in a multi-select", async ({ page }) => {
  await page.goto("/lab");
  await owner(page).fill("grace hopper");
  expect(await sentOwner(page)).toEqual([["owner", "usr_7"]]);
  // the text stays as it was typed until the form is answered
  await expect(owner(page)).toHaveValue("grace hopper");
  await owner(page).fill("Grace Hopper and");
  expect(await sentOwner(page)).toEqual([["owner", "Grace Hopper and"]]);
  await owner(page).fill("usr_19");
  expect(await sentOwner(page)).toEqual([["owner", "usr_19"]]);
});

test("the hidden value of a combobox which takes any text follows the text being disabled", async ({
  page,
}) => {
  await page.goto("/lab");
  const hidden = page.getByRole("form", { name: "Owner" }).locator("[data-combobox-part=value]");
  await expect(hidden).toBeEnabled();
  await owner(page).evaluate((field) => {
    field.disabled = true;
  });
  await expect.poll(() => sentOwner(page)).toEqual([]);
  await owner(page).evaluate((field) => {
    field.disabled = false;
  });
  await expect.poll(() => sentOwner(page)).toEqual([["owner", "usr_42"]]);
});

const reviewer = (page, name) => page.getByRole("combobox", { name });
const CHECK = "/lab/reviewer";
const wrapperOf = (page, name) => page.locator(`#lab-${name}-field`);

/** Runs the action and returns what the live check of the reviewers was sent. */
const checked = async (page, act) => {
  const [request] = await Promise.all([
    page.waitForRequest((sent) => sent.url().endsWith(CHECK)),
    act(),
  ]);
  return [...new URLSearchParams(request.postData() ?? "")];
};

for (const [label, name] of [
  ["in a form", "reviewer"],
  ["outside of a form", "approver"],
]) {
  const title = name === "reviewer" ? "Reviewer" : "Approver";
  test(`a live check of a combobox which takes any text ${label} sends the value of an option and the text typed`, async ({
    page,
  }) => {
    await page.goto("/lab");
    await reviewer(page, title).click();
    // the option is chosen: its value is sent, and the answer shows the label
    const choices = page.getByRole("listbox", { name: title }).getByRole("option");
    expect(await checked(page, () => choices.filter({ hasText: "Knuth" }).click())).toEqual([
      [name, "rev_2"],
    ]);
    await expect(page.getByText("Sent: rev_2")).toBeVisible();
    await expect(reviewer(page, title)).toHaveValue("Donald Knuth");

    // a text which is none of the options is sent as it is, and shown as it is
    expect(
      await checked(page, async () => {
        await reviewer(page, title).fill("Someone else");
        await page.keyboard.press("Tab");
      }),
    ).toEqual([[name, "Someone else"]]);
    await expect(page.getByText("Sent: Someone else")).toBeVisible();
    await expect(reviewer(page, title)).toHaveValue("Someone else");
    expect(
      await wrapperOf(page, name).evaluate((wrapper) => {
        const hidden = wrapper.querySelector("[data-combobox-part=value]");
        const text = wrapper.querySelector("[data-combobox-part=input]");
        return [hidden.name, hidden.value, text.name];
      }),
    ).toEqual([name, "Someone else", ""]);
  });
}

test("a form reset puts the widgets back to what the server wrote", async ({ page }) => {
  await page.goto(FORM);
  await chooseTeam(page, "Design");
  await labels(page).click();
  await options(page, "Labels").filter({ hasText: "bug" }).click();
  await labels(page).pressSequentially("temporary");
  await page.keyboard.press("Enter");
  await assignee(page).fill("");
  await expect(chips(page)).toHaveCount(2);

  await page.getByRole("form", { name: "Task" }).evaluate((form) => form.reset());
  await expect(chips(page)).toHaveCount(0);
  // the team was checked live, and the field which the server answered holds it: the reset goes back
  // to what the form was given all the same
  await expect(team(page)).toHaveValue("");
  await expect(assignee(page)).toHaveValue("Ada Lovelace");
  await expect(labels(page)).toHaveValue("");
  expect(await chosen(page, "pv-team")).toBe("");
  expect(await chosen(page, "pv-assignee")).toBe("Ada Lovelace");
  expect(await chosenAll(page, "pv-labels")).toEqual([]);
  await expect(page.locator("#pv-labels-native option[value='temporary']")).toHaveCount(0);
});

test("the error summary leads to the visible control, which the refused form enhances again", async ({
  page,
}) => {
  page.tolerate(HTTP.unprocessable);
  await page.goto(FORM);
  await page.getByRole("textbox", { name: TITLE }).fill("A title");
  await assignee(page).fill("");
  await page.getByRole("button", { name: "Save" }).click();

  const summary = page.getByRole("group", { name: "There is a problem" });
  await expect(summary).toBeFocused();
  await summary.getByRole("link", { name: "Enter a value" }).click();
  // the answer replaced the form, and the new controls are enhanced: the widget has the id
  await expect(assignee(page)).toBeFocused();
  await expect(assignee(page)).toHaveAttribute("aria-invalid", "true");
  await expect(assignee(page)).toHaveAccessibleDescription(NEEDS_VALUE);
  await expect(page.locator("#pv-assignee-native")).toBeHidden();
  await expect(team(page)).toHaveAttribute("aria-controls", "pv-team-list");
});

// the summary of the errors of an answer, which a form of the showcase always has
const SUMMARY = /<div id="pv-error-summary".*?<\/ul><\/div>/su;

test("a refused form without an error summary focuses the visible input of a combobox", async ({
  page,
}) => {
  page.tolerate(HTTP.unprocessable);
  await page.route("**/tasks", async (route) => {
    if (route.request().method() !== "POST") {
      await route.continue();
      return;
    }
    const response = await route.fetch();
    await route.fulfill({ body: (await response.text()).replace(SUMMARY, ""), response });
  });
  await page.goto(FORM);
  await page.getByRole("textbox", { name: TITLE }).fill("A title");
  await assignee(page).fill("");
  const [refused] = await Promise.all([
    page.waitForResponse((response) => response.status() === HTTP.unprocessable),
    page.getByRole("button", { name: "Save" }).click(),
  ]);
  expect(await refused.text()).not.toContain("pv-error-summary");

  // the first invalid control in the document is the hidden native one no more
  await expect(assignee(page)).toBeFocused();
  await expect(assignee(page)).toHaveAttribute("aria-invalid", "true");
  await expect(page.locator("#pv-assignee-native")).toBeHidden();
  await expect(page.locator("#pv-assignee-native")).not.toHaveAttribute("aria-invalid", ANY_VALUE);
  await expect(page.locator("#pv-assignee-native")).not.toHaveAttribute(
    "aria-describedby",
    ANY_VALUE,
  );
});

const duplicateIds = (page) =>
  page.evaluate(() => {
    const seen = new Set();
    const repeated = [];
    for (const { id } of document.querySelectorAll("[id]")) {
      if (seen.has(id)) {
        repeated.push(id);
      }
      seen.add(id);
    }
    return repeated;
  });

test("a combobox checked live keeps the focus on its input, and its label, once the answer swaps it", async ({
  page,
}) => {
  await page.goto(FORM);
  await team(page).focus();
  await page.keyboard.press("ArrowDown");
  const [answer] = await Promise.all([
    page.waitForResponse((response) => response.url().includes("/tasks/validate-team")),
    page.keyboard.press("Enter"),
  ]);
  expect(await answer.text()).not.toContain("aria-invalid");

  // the field was replaced: the widget of the new one has the id, the focus and the label
  await expect(team(page)).toBeFocused();
  await expect(team(page)).toHaveValue("Platform");
  await expect(team(page)).toHaveAttribute("id", "pv-team");
  await expect(page.locator("label[for=pv-team]")).toHaveCount(1);
  await expect(page.locator("#pv-team")).toHaveCount(1);
  await expect(page.locator("#pv-team-native")).toBeHidden();
  await expect(team(page)).not.toHaveAttribute("aria-invalid", ANY_VALUE);
  expect(await duplicateIds(page)).toEqual([]);

  // an answer which says the team is none of them: the same, with the error read from the input
  await page.locator("#pv-team-native").evaluate((select) => {
    select.add(new Option("Nope", "Nope"));
    select.value = "Nope";
    select.dispatchEvent(new Event("change", { bubbles: true }));
  });
  await expect(team(page)).toHaveAttribute("aria-invalid", "true");
  await expect(team(page)).toHaveAccessibleDescription("Choose one of the teams");
  await expect(team(page)).toBeFocused();
  await expect(team(page)).toHaveAttribute("id", "pv-team");
  await expect(page.locator("label[for=pv-team]")).toHaveCount(1);
  await expect(page.locator("#pv-team-native")).not.toHaveAttribute("aria-invalid", ANY_VALUE);
  expect(await duplicateIds(page)).toEqual([]);
});

test("a form is sent by the keys it is sent by without the script", async ({ browser, page }) => {
  const values = { assignee: "Grace Hopper", labels: ["bug", "docs"], team: "Design" };

  // with the script: the widgets choose, the form is sent by htmx as multipart
  await page.goto(FORM);
  await page.getByRole("textbox", { name: TITLE }).fill(SAVED_TITLE);
  await assignee(page).fill("gra");
  await options(page, "Assignee").filter({ hasText: values.assignee }).click();
  await team(page).click();
  await options(page, "Team").filter({ hasText: values.team }).click();
  await labels(page).click();
  for (const label of values.labels) {
    await options(page, "Labels").filter({ hasText: label }).click();
  }
  // the list stays open for more: none is open over the button
  await page.keyboard.press("Escape");
  const [sent] = await Promise.all([
    page.waitForRequest((request) => request.method() === "POST"),
    page.getByRole("button", { name: "Save" }).click(),
  ]);
  const withScript = multipartPairs(sent.postDataBuffer().toString("latin1"));

  // without it: the native controls choose, the browser sends the form itself
  const plain = await browser.newContext({ javaScriptEnabled: false });
  const bare = await plain.newPage();
  const verifyBare = await guard(bare);
  await bare.goto(FORM);
  await expect(bare.locator("[data-combobox-part=widget]").first()).toBeHidden();
  await bare.getByLabel("Title").fill(SAVED_TITLE);
  await bare.locator("#pv-assignee").selectOption(values.assignee);
  await bare.locator("#pv-team").selectOption(values.team);
  await bare.locator("#pv-labels").selectOption(values.labels);
  const [navigation] = await Promise.all([
    bare.waitForRequest((request) => new URL(request.url()).searchParams.has("title")),
    bare.getByRole("button", { name: "Save" }).click(),
  ]);
  const withoutScript = [...new URL(navigation.url()).searchParams].filter(
    ([name]) => name !== "attachments",
  );
  await plain.close();
  verifyBare();

  expect(withScript.filter(([name]) => name === "labels")).toEqual([
    ["labels", "bug"],
    ["labels", "docs"],
  ]);
  expect(withScript.toSorted(byText)).toEqual(withoutScript.toSorted(byText));
});

/** The name and the value of every field of a multipart body, the files left out. */
const multipartPairs = (body) =>
  [...body.matchAll(/name="(?<name>[^"]*)"\r\n\r\n(?<value>.*?)\r\n--/gsu)]
    .map(({ groups }) => [groups.name, groups.value])
    .filter(([name]) => name !== "attachments");

const MODES = [
  { colorScheme: "light", name: "light", query: "" },
  { colorScheme: "light", name: "dark by the address", query: "?theme=dark" },
  { colorScheme: "dark", name: "dark by the system", query: "" },
];

for (const { colorScheme, name, query } of MODES) {
  test.describe(`axe with a list open, ${name}`, () => {
    test.use({ colorScheme });

    test("the lists of the options, of the chips and of no results", async ({ page }) => {
      await page.goto(`${FORM}${query}`);
      await expect(team(page)).toBeVisible();
      expect(await scan(page)).toEqual([]);

      await team(page).click();
      await expect(options(page, "Team")).toHaveCount(TEAMS);
      await page.keyboard.press("ArrowDown");
      expect(await scan(page)).toEqual([]);

      await team(page).pressSequentially("zzz");
      await expect(page.getByRole("listbox", { name: "Team" })).toContainText("No results");
      expect(await scan(page)).toEqual([]);
      await page.keyboard.press("Escape");

      await labels(page).click();
      await options(page, "Labels").first().click();
      await labels(page).press("ArrowDown");
      await expect(page.getByRole("listbox", { name: "Labels" })).toBeVisible();
      await expect(chips(page)).toHaveCount(1);
      expect(await scan(page)).toEqual([]);

      await assignee(page).click();
      await expect(page.getByRole("listbox", { name: "Assignee" })).toBeVisible();
      expect(await scan(page)).toEqual([]);
    });
  });
}
