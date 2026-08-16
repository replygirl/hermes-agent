// @vitest-environment jsdom
import { describe, expect, it } from "vitest";

import {
  api,
  authedFetch,
  buildWsAuthParam,
  fetchJSON,
  getManagementProfile,
  hermesDashboardConsole,
  setManagementProfile,
} from "./api";

describe("window.hermes dashboard console", () => {
  it("exposes the existing authenticated dashboard helpers", () => {
    expect(window.hermes?.api).toBe(api);
    expect(window.hermes?.dashboard).toBe(hermesDashboardConsole);
    expect(hermesDashboardConsole.api).toBe(api);
    expect(hermesDashboardConsole.fetchJSON).toBe(fetchJSON);
    expect(hermesDashboardConsole.authedFetch).toBe(authedFetch);
    expect(hermesDashboardConsole.buildWsAuthParam).toBe(buildWsAuthParam);
    expect(hermesDashboardConsole.getManagementProfile).toBe(
      getManagementProfile,
    );
    expect(hermesDashboardConsole.setManagementProfile).toBe(
      setManagementProfile,
    );
    expect(hermesDashboardConsole.basePath).toBe("");
  });
});
