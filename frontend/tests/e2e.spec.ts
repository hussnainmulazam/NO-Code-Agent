import { expect, test } from "@playwright/test"

test.describe("Handoff E2E flows", () => {
  test("all public and app routes render with zero console or page errors", async ({
    page,
  }) => {
    const errors: string[] = []
    page.on("pageerror", (err) => errors.push(`pageerror: ${err.message}`))
    page.on("console", (msg) => {
      if (
        msg.type() === "error" &&
        !msg.text().includes("_next/hmr") &&
        !msg.text().includes("favicon.ico")
      ) {
        errors.push(`console.error: ${msg.text()}`)
      }
    })

    const publicRoutes = [
      "/",
      "/login",
      "/signup",
      "/design",
      "/docs",
      "/privacy",
      "/terms",
      "/security",
    ]

    for (const route of publicRoutes) {
      const resp = await page.goto(route)
      expect(resp?.status(), `Route ${route} status`).toBeLessThan(400)
      await expect(page.locator("body")).toBeVisible()
    }

    const protectedRoutes = [
      "/home",
      "/agents",
      "/agents/new",
      "/templates",
      "/approvals",
      "/runs",
      "/connections",
      "/usage",
      "/settings",
    ]

    for (const route of protectedRoutes) {
      await page.goto(route)
      // Unauthenticated sessions must redirect to login with next parameter
      await expect(page).toHaveURL(new RegExp(`/login\\?next=`))
      await expect(page.getByRole("heading", { name: "Sign in to Handoff" })).toBeVisible()
    }

    expect(errors).toEqual([])
  })

  test("signup page renders and validates form with Google auth option", async ({ page }) => {
    await page.goto("/signup")
    await expect(page.getByText("Create your account")).toBeVisible()
    await expect(page.getByLabel("Email")).toBeVisible()
    await expect(page.getByLabel("Password")).toBeVisible()
    await expect(page.getByRole("button", { name: "Create account" })).toBeVisible()
    await expect(page.getByRole("button", { name: "Continue with Google" })).toBeVisible()
  })

  test("login page renders with password and Google auth options", async ({ page }) => {
    await page.goto("/login")
    await expect(page.getByRole("heading", { name: "Sign in to Handoff" })).toBeVisible()
    await expect(page.getByLabel("Email")).toBeVisible()
    await expect(page.getByLabel("Password")).toBeVisible()
    await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible()
    await expect(page.getByRole("button", { name: "Continue with Google" })).toBeVisible()
  })
})
