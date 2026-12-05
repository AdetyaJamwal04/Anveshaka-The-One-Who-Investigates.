import { fireEvent, render, screen } from "@testing-library/react";
import Navbar from "@/components/Navbar";
import { ThemeProvider } from "@/components/ThemeProvider";

jest.mock("next/navigation", () => ({
  usePathname: () => "/research",
}));

describe("Navbar", () => {
  beforeEach(() => {
    window.matchMedia = jest.fn().mockImplementation((query: string) => ({
      matches: false,
      media: query,
      addEventListener: jest.fn(),
      removeEventListener: jest.fn(),
    }));
  });

  it("renders single non-heading brand wordmark, Research/Library links, ThemeToggle, and mobile menu", () => {
    const { container } = render(
      <ThemeProvider>
        <Navbar />
      </ThemeProvider>
    );

    expect(container.querySelector("h1")).toBeNull();
    expect(screen.getByText("Anveshaka")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Research" })).toHaveAttribute("href", "/research");
    expect(screen.getByRole("link", { name: "New Research" })).toHaveAttribute("href", "/research");
    expect(screen.getByRole("link", { name: "Library" })).toHaveAttribute("href", "/reports");
    expect(screen.queryByText(/Provenance/i)).not.toBeInTheDocument();
    expect(screen.getByRole("radiogroup", { name: /Color theme selection/i })).toBeInTheDocument();

    const menuBtn = screen.getByRole("button", { name: /Toggle navigation menu/i });
    fireEvent.click(menuBtn);
    expect(screen.getAllByRole("link", { name: /Library/i }).length).toBeGreaterThanOrEqual(2);
  });
});
