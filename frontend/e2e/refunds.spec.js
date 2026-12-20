import { test, expect } from "@playwright/test";

import { env } from "node:process";

async function signIn(page, key) {
  await page.getByLabel("Access key").fill(key);
  await page.getByRole("button", { name: "Sign in" }).click();
}

for (const [sample, outcome, reason] of [
  ["camera", "eligible", "Not required"],
  ["tablet", "rejected", "Order is not returnable."],
  ["laptop", "pending approval", "Customer Operations Manager"],
]) {
  test(`TechMart ${sample} is ${outcome}`, async ({ page }) => {
    await page.goto("/index.html");
    await signIn(page, env.E2E_REQUESTER);
    await page.getByRole("button", { name: "Agent planner", exact: true }).click();
    await page.getByLabel("Skill", { exact: true }).selectOption("process_refund");
    await expect(page.getByLabel("refund amount")).toBeVisible();
    await page.getByLabel("Evaluation date and sample").selectOption(sample);
    const response = page.waitForResponse("**/api/plans/refund");
    await page.getByRole("button", { name: "Check refund policy" }).click();
    const result = await (await response).json();
    expect(result.execution_started).toBe(false);
    expect(result.execution_allowed).toBe(false);
    const summary = page.locator(".refund-decision");
    await expect(summary.locator(".plan-status")).toHaveText(outcome);
    await expect(summary).toContainText(reason);
    await expect(summary).toContainText("TM-REFUND-001 v2.1");
    await expect(page.locator(".plan-results")).not.toContainText("execute refund");
    await page.getByLabel("refund amount").fill("1");
    await expect(summary).toHaveCount(0);
    if (sample === "laptop") {
      const sandbox = page.locator(".sandbox-run");
      const status = sandbox.getByRole("status");
      const order = page.getByRole("button", { name: /ORD-18291/ });
      await page.getByRole("button", { name: "Reviews", exact: true }).click();
      await order.click();
      await sandbox.getByText("Check sandbox gate").click();
      await expect(status).toContainText("blocked · 0/3");
      await page.getByText("Sign out").click();
      await signIn(page, env.E2E_MANAGER);
      await page.getByRole("button", { name: "Reviews", exact: true }).click();
      await page.getByRole("button", { name: /ORD-18291/ }).click();
      await expect(page.locator(".review-detail")).toContainText("TM-REFUND-001 v2.1");
      await page.getByRole("button", { name: "Approve" }).click();
      await page.getByText("Confirm approve").click();
      await expect(page.locator(".review-detail > .review-history")).toContainText("approved / manager");
      await page.getByText("Sign out").click();
      await signIn(page, env.E2E_REQUESTER);
      await page.getByRole("button", { name: "Reviews", exact: true }).click();
      await expect(page.getByRole("button", { name: /ORD-18291/ })).toContainText("approved");
      await order.click();
      await sandbox.getByText("Simulate refund").click();
      await expect(status).toContainText("ready · 1/3");
      for (const verb of ["Simulate", "Retry"]) {
        await sandbox.getByLabel("Test scenario").selectOption("fail");
        await sandbox.getByText(verb + " ticket update").click();
        await expect(sandbox.getByText("Sandbox history (" + (verb === "Retry" ? 4 : 3) + ")")).toBeVisible();
        await expect(status).toContainText("failed · 1/3");
      }
      await sandbox.getByText("Retry ticket update").click();
      await expect(status).toContainText("ready · 2/3");
      await sandbox.getByLabel("Test scenario").selectOption("lost_response");
      await sandbox.getByText("Simulate notification").click();
      await expect(status).toContainText("uncertain · 2/3");
      await page.getByText("Sign out").click();
      await signIn(page, env.E2E_MANAGER);
      await page.getByRole("button", { name: "Reviews", exact: true }).click();
      await page.getByText("All plans", { exact: true }).click();
      await order.click();
      await sandbox.getByText("Reconcile receipt").click();
      await expect(status).toContainText("completed · 3/3");
      await expect(sandbox.locator("code")).toHaveCount(3);
    }
  });
}

test("manager exercises and independent publication", async ({ page }) => {
  await page.goto("/index.html");
  await signIn(page, env.E2E_MANAGER);
  const open = page.getByRole("button", { name: "Workflows", exact: true });
  await open.click();
  const status = page.locator(".workflows [role=status]");
  await page.getByText("Check route").click();
  await expect(status).toContainText("rejected");
  await page.getByLabel("Proposed route").selectOption("Tier 2 support");
  await page.getByText("Check route").click();
  await expect(status).toContainText("approved");
  await page.getByLabel("Workflow", { exact: true }).selectOption("Discount");
  await page.getByText("Check route").click();
  await expect(status).toContainText("Sales Manager");
  await page.getByLabel("Workflow", { exact: true }).selectOption("Onboarding");
  await expect(page.getByText(/Synthetic HR policy TM-HR-001/)).toBeVisible();
  await expect(page.getByText("Create sample tasks")).toBeDisabled();
  await page.getByText("Submit HR policy for review").click();
  await expect(page.getByText(/A different manager must review/)).toBeVisible();
  await page.getByRole("button", { name: /Check ticket status/ }).click();
  await expect(page.getByLabel("Additional manual step")).toHaveValue(/Check ticket/);
  await page.getByText("Submit for review").click();
  await expect(page.getByText(/Waiting for another manager/)).toBeVisible();
  await page.getByText("Sign out").click();
  await signIn(page, env.E2E_SECOND);
  await open.click();
  await page.getByText("Publish change").click();
  await expect(page.getByText(/Current version 1.0.0\+review/)).toBeVisible();
  await page.getByLabel("Workflow", { exact: true }).selectOption("Onboarding");
  await page.getByText("Read policy and review history").click();
  await expect(page.locator(".policy-text")).toContainText("Complete security awareness training");
  await page.getByText("Approve for demo").click();
  await expect(page.getByText("Create sample tasks")).toBeEnabled();
  await page.getByLabel("Start date").fill("2027-01-15");
  await page.getByText("Create sample tasks").click();
  await expect(status).toContainText("Schedule company orientation");
  await expect(status.locator("div")).toHaveCount(8);
});

test("operations is restricted and shows degraded dependencies", async ({ page }) => {
  await page.goto("/index.html");
  await signIn(page, env.E2E_REQUESTER);
  const status = page.getByRole("button", { name: "System status" });
  await expect(page.getByText("Sign out")).toBeVisible();
  await expect(status).toHaveCount(0);
  await page.getByText("Sign out").click();
  await signIn(page, env.E2E_MANAGER);
  await page.route("**/api/operations", (route) => route.fulfill({ json: {
    ready: false, services: { postgres: true, reviews: true, neo4j: false },
    workflows_enabled: false, embeddings_configured: false,
    alerts: { stalled_approvals: 2, ingestion_failures: 0, failed_steps: 0, uncertain_steps: 1 },
  } }));
  await status.click();
  await expect(page.getByText("Order graph unavailable")).toBeVisible();
  await expect(page.getByText("Paused", { exact: true })).toBeVisible();
  await expect(page.getByText(/Approvals waiting/)).toBeVisible();
  await expect(page.getByText(/Uncertain outcomes/)).toBeVisible();
});
