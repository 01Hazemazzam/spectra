import { type ComponentType, lazy, type LazyExoticComponent } from "react";

export type Workspace = { id: string; name: string; page: LazyExoticComponent<ComponentType> | null };
const page = (load: () => Promise<Record<string, unknown>>, name: string) =>
  lazy(async () => ({ default: (await load())[name] as ComponentType }));

/**
 * The sidebar, in the order of the signal chain. `page: null` means not built yet.
 */
export const GROUPS: Workspace[][] = [
  [{ id: "overview", name: "Overview", page: page(() => import("./overview/OverviewPage"), "OverviewPage") }],
  [
    { id: "generator", name: "Signal Generator", page: page(() => import("./generator/GeneratorPage"), "GeneratorPage") },
    { id: "analyzer", name: "Spectrum Analyzer", page: page(() => import("./analyzer/AnalyzerPage"), "AnalyzerPage") },
    { id: "modulation", name: "Modulation Laboratory", page: page(() => import("./modulation/ModulationPage"), "ModulationPage") },
    { id: "filter", name: "Filter Designer", page: page(() => import("./filter/FilterPage"), "FilterPage") },
    { id: "channel", name: "Channel Simulator", page: page(() => import("./channel/ChannelPage"), "ChannelPage") },
  ],
  [
    { id: "detection", name: "Signal Detection", page: page(() => import("./detection/DetectionPage"), "DetectionPage") },
    { id: "adaptive", name: "Adaptive Filtering", page: page(() => import("./adaptive/AdaptivePage"), "AdaptivePage") },
    { id: "receiver", name: "Communication Receiver", page: page(() => import("./receiver/ReceiverPage"), "ReceiverPage") },
  ],
  [
    { id: "performance", name: "Performance Laboratory", page: page(() => import("./performance/PerformancePage"), "PerformancePage") },
    { id: "experiments", name: "Experiments", page: page(() => import("./experiments/ExperimentsPage"), "ExperimentsPage") },
  ],
  [
    { id: "documentation", name: "Documentation", page: page(() => import("./documentation/DocumentationPage"), "DocumentationPage") },
    { id: "settings", name: "Settings", page: page(() => import("./settings/SettingsPage"), "SettingsPage") },
  ],
];
export const WORKSPACES = GROUPS.flat();
