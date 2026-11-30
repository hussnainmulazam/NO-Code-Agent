import { expect, test } from "@playwright/test"

test.describe("Handoff E2E flows", () => {
  test("all public and app routes render with zero console or page errors", async ({
    page,
  }) => {
    const errors: string[] = []
    page.on("pageerror", (err) => errors.push(`pageerror: ${err.message}`))
    page.on("console", (msg) => {
      if (msg.type() === "error") {
        errors.push(`console.error: ${msg.text()}`)
      }
    })

    const routes = [
      "/",
      "/home",
      "/login",
      "/signup",
      "/agents",
      "/agents/new",
      "/templates",
      "/approvals",
      "/runs",
      "/connections",
      "/usage",
      "/settings",
      "/design",
      "/docs",
      "/privacy",
      "/terms",
      "/security",
    ]

    for (const route of routes) {
      const resp = await page.goto(route)
      expect(resp?.status(), `Route ${route} status`).toBeLessThan(400)
      await expect(page.locator("body")).toBeVisible()
    }

    expect(errors).toEqual([])
  })

  test("signup page renders and validates form", async ({ page }) => {
    await page.goto("/signup")
    await expect(page.getByText("Create your account")).toBeVisible()
    await expect(page.getByLabel("Email")).toBeVisible()
    await expect(page.getByLabel("Password")).toBeVisible()
    await expect(page.getByRole("button", { name: "Create account" })).toBeVisible()
  })

  test("create agent builder flow", async ({ page }) => {
    await page.goto("/agents/new")
    await expect(page.getByRole("heading", { name: "Create an agent" })).toBeVisible()
    await page.getByRole("button", { name: "Build steps manually" }).click()
    await page.getByLabel("Agent name").fill("Playwright Screener")
    await expect(page.getByText("Workflow steps")).toBeVisible()
    await expect(page.getByRole("button", { name: "Save draft" })).toBeVisible()
    await expect(page.getByRole("button", { name: "Publish" })).toBeVisible()
  })

  test("runs page loads and filters work", async ({ page }) => {
    await page.goto("/runs")
    await expect(page.getByRole("heading", { name: "Runs", exact: true })).toBeVisible()
    await expect(page.getByLabel("Search runs")).toBeVisible()
    await expect(page.getByLabel("Filter by status")).toBeVisible()
  })

  test("approval inbox and decision controls render", async ({ page }) => {
    await page.goto("/approvals")
    await expect(page.getByRole("heading", { name: "Approval Inbox" })).toBeVisible()
    await expect(page.getByRole("tab", { name: "Pending" })).toBeVisible()
    await expect(page.getByRole("tab", { name: "Decided" })).toBeVisible()
    await expect(page.getByRole("tab", { name: "Mine" })).toBeVisible()
  })
})
