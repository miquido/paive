import { expect } from "@playwright/test";
import { HTTP, test } from "./fixtures.mjs";

const POLISH_URL = /[?&]lang=pl(?:&|$)/u;

test("the switch makes the page Polish, and an action of the page stays Polish", async ({
  page,
}) => {
  await page.goto("/tasks/1");
  await expect(page.locator("html")).toHaveAttribute("lang", "en");

  await page.getByRole("link", { name: "Polski" }).click();
  await expect(page).toHaveURL(POLISH_URL);
  await expect(page.locator("html")).toHaveAttribute("lang", "pl");
  await expect(page.getByRole("link", { name: "Zadania" })).toBeVisible();

  // the fragment of the action asks without the parameter of its own, from a page which has it
  await page.getByRole("button", { exact: true, name: "Edytuj" }).click();
  await expect(page.getByRole("button", { name: "Zapisz" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Anuluj" })).toBeVisible();
  await page.getByRole("button", { name: "Anuluj" }).click();
  await expect(page.getByRole("button", { exact: true, name: "Edytuj" })).toBeVisible();

  // and back: the default language needs no parameter
  await page.getByRole("link", { name: "English" }).click();
  await expect(page).not.toHaveURL(POLISH_URL);
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
});

test("an error page of a Polish request is Polish", async ({ page }) => {
  page.tolerate(404);
  await page.goto("/there-is-nothing-here?lang=pl");
  await expect(
    page.getByRole("heading", { level: 1, name: "Nie znaleziono strony" }),
  ).toBeVisible();
});

const STREAM = 20_000;

test("the flow page in Polish: headings, link lists, answers and live messages", async ({
  page,
}) => {
  page.tolerate(HTTP.unprocessable);
  await page.goto("/flow?lang=pl");
  await expect(page.getByRole("heading", { level: 2, name: "Potok wydań" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: "Budowa na żywo" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: "Usługi" })).toBeVisible();
  const pipeline = page.getByRole("region", { exact: true, name: "Potok wydań" });
  // a node by the name of its group, or by its title when the title is the button which picks it
  const stage = (graph, name) =>
    graph.getByRole("group", { exact: true, name }).or(
      graph.locator("[data-graph-node]").filter({
        has: graph
          .page()
          .locator(`xpath=./*/button[@data-graph-select][normalize-space()="${name}"]`),
      }),
    );
  // the hidden list of the links which leave a node, in the words of the library in Polish
  await expect(
    stage(pipeline, "Budowanie").getByRole("list", { name: "Powiązania" }),
  ).toContainText("Prowadzi do");
  // the action of the page stays Polish: the node is drawn again with the same words, in the next
  // state - the showcase keeps the stages for every test, so they start where earlier ones left
  const states = ["czeka", "w toku", "gotowe"];
  const state = stage(pipeline, "Budowanie").getByText(
    new RegExp(`^(?:${states.join("|")})$`, "u"),
  );
  const before = await state.textContent();
  const after = states[(states.indexOf(before) + 1) % states.length];
  await stage(pipeline, "Budowanie").getByRole("button", { name: "Dalej" }).click();
  await expect(stage(pipeline, "Budowanie").getByText(after, { exact: true })).toBeVisible();
  await expect(stage(pipeline, "Budowanie").getByRole("button", { name: "Dalej" })).toBeVisible();
  // the stream of the live graph was asked for in Polish: each message is, too
  const live = page.getByRole("region", { exact: true, name: "Budowa na żywo" });
  await expect(stage(live, "Testy").getByText("w toku")).toBeVisible({ timeout: STREAM });
  await expect(stage(live, "Kolejka").getByText("gotowe")).toBeVisible();
  await expect(live.locator("text[data-graph-text]").filter({ hasText: "zbudowano" })).toHaveCount(
    1,
  );
  // the form of the services refuses a blank name in Polish
  const form = page.getByRole("form", { name: "Dodaj usługę" });
  await form.getByRole("button", { name: "Dodaj usługę" }).click();
  // the message is in the summary and under the field, which it describes
  await expect(form.getByRole("textbox", { name: "Nazwa" })).toHaveAccessibleDescription(
    /Podaj nazwę/u,
  );
});
