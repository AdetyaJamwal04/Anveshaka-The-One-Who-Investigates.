import { render, screen } from "@testing-library/react";
import PipelineTracker from "@/components/PipelineTracker";
import type { CalmStageState } from "@/lib/types";

describe("PipelineTracker", () => {
  it("renders calm customer-facing stages with active aria-current and source pill", () => {
    const stages: CalmStageState[] = [
      { name: "Understanding", status: "completed" },
      { name: "Searching", status: "active" },
      { name: "Verifying", status: "pending" },
      { name: "Writing", status: "pending" },
    ];

    render(
      <PipelineTracker
        stages={stages}
        statusText="Exploring sources across key angles..."
        sourceCount={12}
      />
    );

    expect(screen.getByText("Understanding")).toBeInTheDocument();
    expect(screen.getByText("Searching")).toBeInTheDocument();
    expect(screen.getByText("Verifying")).toBeInTheDocument();
    expect(screen.getByText("Writing")).toBeInTheDocument();
    expect(screen.getByText("Exploring sources across key angles...")).toBeInTheDocument();
    expect(screen.getByText("12 sources")).toBeInTheDocument();

    const activeStep = screen.getByText("Searching").closest("[aria-current='step']");
    expect(activeStep).not.toBeNull();
  });
});
