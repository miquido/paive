// The avatar group of the lab (ui.avatar_group): the avatars overlap, and every initial stays whole.
import { expect } from "@playwright/test";
import { test } from "./fixtures.mjs";

// the ring of the surface each avatar draws over the one before it, and what the text may differ by
// between the font renderers
const RING = 2;
const ROUNDING = 0.5;
const REVIEWERS = 3;

test("shows every initial whole, clear of the ring of the next avatar", async ({ page }) => {
  await page.goto("/lab");
  const avatars = await page
    .getByRole("group", { exact: true, name: "Reviewers" })
    .evaluate((group) =>
      [...group.children].map((avatar) => {
        const initials = document.createRange();
        initials.selectNodeContents(avatar);
        return {
          left: avatar.getBoundingClientRect().left,
          right: initials.getBoundingClientRect().right,
        };
      }),
    );
  expect(avatars).toHaveLength(REVIEWERS);
  for (const [index, next] of avatars.slice(1).entries()) {
    expect(avatars[index].right).toBeLessThanOrEqual(next.left - RING + ROUNDING);
  }
});
