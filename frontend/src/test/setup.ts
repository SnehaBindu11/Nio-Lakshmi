import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

afterEach(() => {
  cleanup();
  window.sessionStorage.clear();
  window.localStorage.clear();
});

// jsdom does not implement scrolling or layout; the UI only calls these for convenience.
Element.prototype.scrollIntoView = function scrollIntoView() {};
