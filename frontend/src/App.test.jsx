// @vitest-environment jsdom
import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import App from "./App";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("sends the refund reason and distinguishes no tools from unchecked tools", async () => {
  const skill = { skill_id: "process_refund", name: "Refund", inputs: ["refund_reason"], steps: [] };
  const plans = [];
  vi.stubGlobal("fetch", async (url, options) => {
    if (url.endsWith("/api/plans")) {
      plans.push(JSON.parse(options.body));
      return Response.json({ status: "blocked_missing_inputs", steps: [] });
    }
    return Response.json(url.endsWith("/api/skills") ? { skills: [skill] } : skill);
  });
  render(<App />);
  fireEvent.click(screen.getByRole("button", { name: "Agent planner" }));
  fireEvent.change(await screen.findByLabelText("refund reason"), { target: { value: "Defect" } });
  const submit = screen.getByText("Build execution plan");
  fireEvent.click(submit);
  await waitFor(() => expect(plans[0]).toMatchObject({
    inputs: { refund_reason: "Defect" }, available_tools: [],
  }));
  fireEvent.change(screen.getByLabelText("Tool availability"), { target: { value: "skip" } });
  fireEvent.click(await screen.findByText("Build execution plan"));
  await waitFor(() => expect(plans[1].available_tools).toBeNull());
});
