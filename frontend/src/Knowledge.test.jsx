// @vitest-environment jsdom
import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import Knowledge from "./Knowledge";

afterEach(cleanup);

it("navigates from a search citation to an order and related procedure", async () => {
  const policy = { id: 1, title: "Refund policy", version: "2.1", source_id: "TM-REFUND-001" };
  const sop = { id: 2, title: "Refund SOP", version: "1.4", source_id: "TM-SOP-REFUND-001" };
  const request = vi.fn(async (url) => {
    if (url.endsWith("/documents")) return { documents: [policy, sop] };
    if (url.endsWith("/search")) return { results: [{ ...policy, chunk_id: 7, distance: 0.14 }] };
    if (url.endsWith("/orders/ORD-18291")) return {
      order_id: "ORD-18291", customer_id: "CUST-1001", policy_id: policy.source_id,
      policy_version: "2.1", procedure_id: sop.source_id,
    };
    return { chunks: [{ id: 7, content: url.endsWith("/2") ? "Verify the customer" : "Manager approval" }] };
  });
  render(<Knowledge request={request} />);
  await screen.findByText("Manager approval");
  const mode = screen.getByLabelText("Search mode");
  fireEvent.change(mode, { target: { value: "semantic" } });
  fireEvent.change(screen.getByLabelText("Search documents"), { target: { value: "refund" } });
  fireEvent.click(screen.getByText("Search"));
  await screen.findByText(/Distance 0.140/);
  fireEvent.change(mode, { target: { value: "order" } });
  fireEvent.click(screen.getByText("Explore"));
  await screen.findByText("CUST-1001");
  fireEvent.click(screen.getByText("Follow procedure"));
  expect(await screen.findByText("Verify the customer")).toBeTruthy();
});
