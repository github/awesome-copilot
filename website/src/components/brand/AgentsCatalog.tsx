import { ChevronDownIcon, DownloadIcon, MarkGithubIcon } from "@primer/octicons-react";
import {
  ActionMenu,
  Box,
  Button,
  CTABanner,
  Card,
  Checkbox,
  FormControl,
  Grid,
  Heading,
  Pagination,
  Section,
  Stack,
  Text,
  useTheme,
} from "@primer/react-brand";
import { clsx } from "clsx";
import { useMemo, useState } from "react";

import { PageShell } from "./PageShell";
import { AgentsIcon } from "./AgentsIcon";
import { CatalogSortControl, CATALOG_SORT_OPTIONS } from "./CatalogSortControl";
import { CatalogSearch } from "./CatalogSearch";
import {
  CatalogResourceSizeControl,
  CATALOG_RESOURCE_SIZE_OPTIONS,
  DEFAULT_CATALOG_RESOURCE_SIZE,
  type CatalogResourceSize,
} from "./CatalogResourceSizeControl";
import { daysSince, matchesCatalogSearch, toggleValue, updatedBuckets, updatedBucketOf } from "./catalogFilters";
import { pageHref } from "./pageHref";
import { downloadFile } from "./resourceActions";
import { useCatalogPageFocus } from "./useCatalogPageFocus";
import type { SearchItem } from "./searchIndex";
import styles from "./styles/agents.module.css";

const CONTRIBUTE_URL =
  "https://github.com/github/awesome-copilot/blob/main/docs/README.agents.md#how-to-contribute";
const REQUEST_URL = "https://github.com/github/awesome-copilot/issues/new";

const RAW_BASE = "https://raw.githubusercontent.com/github/awesome-copilot/main";
const GITHUB_BASE = "https://github.com/github/awesome-copilot/blob/main";
const INSTALL_REDIRECT = "https://aka.ms/awesome-copilot/install/agent";

/** An agent record as emitted into public/data/agents.json. */
export type AgentItem = {
  id: string;
  title: string;
  description: string;
  model?: unknown;
  tools?: string[];
  path: string;
  filename: string;
  lastUpdated: string;
};

/** Filter facets emitted alongside the items in public/data/agents.json. */
export type AgentFilters = {
  models?: unknown[];
  tools?: string[];
};

export const agentSourceUrl = (agent: AgentItem) => `${GITHUB_BASE}/${agent.path}`;

export const downloadUrl = (agent: AgentItem) => `${RAW_BASE}/${agent.path}`;

/**
 * VS Code deep link, matching the scheme used by the agent detail pages
 * (`src/lib/detail-page.ts`): an `aka.ms` redirect wrapping the editor URI.
 */
export const installUrl = (agent: AgentItem, insiders = false) => {
  const editor = insiders ? "vscode-insiders" : "vscode";
  const innerUrl = `${editor}:chat-agent/install?url=${encodeURIComponent(
    downloadUrl(agent),
  )}`;
  return `${INSTALL_REDIRECT}?url=${encodeURIComponent(innerUrl)}`;
};

const agentDetailHref = (agent: AgentItem) => pageHref(`agent/${agent.id}`);

/** `model` may be a single name or a list of accepted models. */
const modelsOf = (agent: AgentItem): string[] => flattenNames(agent.model);

function flattenNames(value: unknown): string[] {
  if (typeof value === "string") return [value];
  if (Array.isArray(value)) return value.flatMap(flattenNames);
  return [];
}

const uniqueSorted = (values: string[]) =>
  Array.from(new Set(values)).sort((a, b) => a.localeCompare(b));

type FilterGroupId = "model" | "tools" | "updated";

type FilterState = Record<FilterGroupId, string[]>;

const emptyFilters: FilterState = { model: [], tools: [], updated: [] };

type SortMode = "az" | "newest";

/**
 * Long facets collapse behind a "Show N more" toggle, matching the prototype's
 * extensions page. Real data produces far longer option lists than the
 * prototype's hardcoded arrays, so every catalog needs this.
 */
const FILTER_COLLAPSE_LIMIT = 10;

/**
 * The Agents catalog, ported from the design prototype's `agents.tsx`. The
 * prototype's hardcoded array and hardcoded model/capability options are
 * replaced by build-time data; the layout, filters, and interactions are
 * unchanged.
 */
export function AgentsCatalog({
  agents,
  filters: dataFilters,
  searchIndex,
  contributorsTotal,
}: {
  agents: AgentItem[];
  filters?: AgentFilters;
  searchIndex?: SearchItem[];
  contributorsTotal?: number;
}) {
  const { colorMode } = useTheme();
  const [sortMode, setSortMode] = useState<SortMode>("az");
  const [query, setQuery] = useState("");
  const [pageSize, setPageSize] = useState<CatalogResourceSize>(
    DEFAULT_CATALOG_RESOURCE_SIZE,
  );
  const [currentPage, setCurrentPage] = useState(1);
  const focusCatalogPage = useCatalogPageFocus();
  const [mobileFiltersOpen, setMobileFiltersOpen] = useState(false);
  const [filters, setFilters] = useState<FilterState>(emptyFilters);
  const [expandedGroups, setExpandedGroups] = useState<
    Record<FilterGroupId, boolean>
  >({ model: false, tools: false, updated: false });
  const toggleGroupExpanded = (groupId: FilterGroupId) => {
    setExpandedGroups((prev) => ({ ...prev, [groupId]: !prev[groupId] }));
  };

  const filterGroups = useMemo<
    { id: FilterGroupId; label: string; options: string[] }[]
  >(() => {
    const models = dataFilters?.models
      ? uniqueSorted(flattenNames(dataFilters.models))
      : uniqueSorted(agents.flatMap(modelsOf));
    const tools = dataFilters?.tools
      ? uniqueSorted(dataFilters.tools)
      : uniqueSorted(agents.flatMap((agent) => agent.tools ?? []));
    return [
      { id: "model", label: "Model", options: models },
      { id: "tools", label: "Tools", options: tools },
      {
        id: "updated",
        label: "Last updated",
        options: updatedBuckets.map((bucket) => bucket.label),
      },
    ];
  }, [agents, dataFilters]);

  const sortedAgents = useMemo(() => {
    const copy = agents.filter((agent) => {
      const modelSet = new Set(modelsOf(agent));
      const toolSet = new Set(agent.tools ?? []);
      const modelOk =
        filters.model.length === 0 ||
        filters.model.some((model) => modelSet.has(model));
      const toolsOk =
        filters.tools.length === 0 ||
        filters.tools.every((tool) => toolSet.has(tool));
      const updatedOk =
        filters.updated.length === 0 ||
        filters.updated.includes(updatedBucketOf(daysSince(agent.lastUpdated)));
      return modelOk && toolsOk && updatedOk && matchesCatalogSearch(query, [
        agent.title, agent.id, agent.description, ...modelsOf(agent), ...(agent.tools ?? []),
      ]);
    });
    if (sortMode === "newest") {
      copy.sort((a, b) => daysSince(a.lastUpdated) - daysSince(b.lastUpdated));
    } else {
      copy.sort((a, b) => a.title.localeCompare(b.title));
    }
    return copy;
  }, [agents, filters, sortMode, query]);

  const toggleFilter = (groupId: FilterGroupId, option: string) => {
    setFilters((prev) => ({
      ...prev,
      [groupId]: toggleValue(prev[groupId], option),
    }));
    setCurrentPage(1);
  };

  const clearFilters = () => {
    setFilters(emptyFilters);
    setCurrentPage(1);
  };

  const activeFilterCount =
    filters.model.length + filters.tools.length + filters.updated.length;
  const hasActiveFilters = activeFilterCount > 0;
  const pageCount = Math.max(1, Math.ceil(sortedAgents.length / pageSize));
  const page = Math.min(currentPage, pageCount);
  const visibleAgents = sortedAgents.slice((page - 1) * pageSize, page * pageSize);

  return (
    <PageShell
      styles={styles}
      currentPage="agents"
      searchIndex={searchIndex}
      contributorsTotal={contributorsTotal}
      searchAriaLabel="Search agents"
    >
      <Box className={clsx(styles.hero, "heading-texture")}>
        <div className={styles.heroInner}>
          <AgentsIcon className={styles.heroIcon} />
          <Heading as="h1" size="3" className={styles.heroHeading}>
            Agents
          </Heading>
          <Text as="p" size="300" variant="muted" className={styles.heroText}>
            Specialized agents that enhance GitHub Copilot for specific
            technologies, workflows, and domains — contributed and curated by
            the community.
          </Text>
        </div>
      </Box>

      <Section
        id="catalog"
        tabIndex={-1}
        paddingBlockStart="none"
        paddingBlockEnd="none"
      >
        <Box className={styles.catalog}>
          <aside className={styles.filterNav} aria-label="Filter agents">
            <button
              type="button"
              className={styles.filterToggle}
              aria-expanded={mobileFiltersOpen}
              onClick={() => setMobileFiltersOpen((open) => !open)}
            >
              <span>
                Filters{hasActiveFilters ? ` (${activeFilterCount})` : ""}
              </span>
              <ChevronDownIcon
                size={16}
                className={clsx(
                  styles.filterToggleChevron,
                  mobileFiltersOpen && styles.filterToggleChevronOpen,
                )}
              />
            </button>
            <div
              className={clsx(
                styles.filterBody,
                !mobileFiltersOpen && styles.filterBodyCollapsed,
              )}
            >
              {filterGroups.map((group) => {
                const isExpandable =
                  group.options.length > FILTER_COLLAPSE_LIMIT;
                const expanded = expandedGroups[group.id];
                const visibleOptions =
                  isExpandable && !expanded
                    ? group.options.slice(0, FILTER_COLLAPSE_LIMIT)
                    : group.options;
                return (
                  <div className={styles.filterGroup} key={group.id}>
                    <Text as="h2" size="100" className={styles.filterHeading}>
                      {group.label}
                    </Text>
                    <div className={styles.filterOptions}>
                      {visibleOptions.map((option) => (
                        <div className={styles.filterOption} key={option}>
                          <FormControl>
                            <Checkbox
                              checked={filters[group.id].includes(option)}
                              onChange={() => toggleFilter(group.id, option)}
                            />
                            <FormControl.Label>{option}</FormControl.Label>
                          </FormControl>
                        </div>
                      ))}
                    </div>
                    {isExpandable ? (
                      <button
                        type="button"
                        className={styles.showMoreButton}
                        aria-expanded={expanded}
                        onClick={() => toggleGroupExpanded(group.id)}
                      >
                        {expanded
                          ? "Show less"
                          : `Show ${group.options.length - FILTER_COLLAPSE_LIMIT} more`}
                      </button>
                    ) : null}
                  </div>
                );
              })}
              {hasActiveFilters ? (
                <div className={styles.filterActions}>
                  <Button
                    variant="secondary"
                    size="medium"
                    hasArrow={false}
                    onClick={clearFilters}
                  >
                    Clear all ({activeFilterCount})
                  </Button>
                </div>
              ) : null}
            </div>
          </aside>

          <Box className={styles.catalogMain}>
            <Box className={styles.toolbar}>
              <CatalogSearch
                category="agents"
                value={query}
                count={sortedAgents.length}
                onChange={(value) => {
                  setQuery(value);
                  setCurrentPage(1);
                }}
              />
              <CatalogSortControl
                ariaLabel="Sort agents"
                value={sortMode}
                options={CATALOG_SORT_OPTIONS}
                styles={styles}
                onChange={(value) => {
                  setSortMode(value);
                  setCurrentPage(1);
                }}
              />
              <div className={styles.toolbarDivider} aria-hidden="true" />
              <CatalogResourceSizeControl
                ariaLabel="Agents per page"
                value={pageSize}
                options={CATALOG_RESOURCE_SIZE_OPTIONS}
                styles={styles}
                onChange={(value) => {
                  setPageSize(value);
                  setCurrentPage(1);
                }}
              />
            </Box>
            <Box className={styles.gridFrame} data-mode={colorMode}>
              <Box className={styles.gridContent}>
                <Grid
                  className={styles.threeUp}
                  columnGap="none"
                  rowGap="none"
                  enableGutters={false}
                >
                  {visibleAgents.map((agent) => (
                    <Grid.Column
                      key={agent.id}
                      span={{ xsmall: 12, medium: 6, large: 6 }}
                      className={styles.col}
                    >
                      <Box className={clsx(styles.item, styles.itemHover)}>
                        <Card
                          href={agentDetailHref(agent)}
                          fullWidth
                          ctaVariant="none"
                          backgroundColor="none"
                          className={styles.card}
                        >
                          <Card.Heading as="h2">{agent.title}</Card.Heading>
                          <Card.Description>
                            <span className={styles.cardDescText}>
                              {agent.description}
                            </span>
                          </Card.Description>
                        </Card>
                        <div className={styles.cardActions}>
                          <ActionMenu mode="split-button" menuAlignment="start">
                            <ActionMenu.Button
                              as="a"
                              href={installUrl(agent)}
                              variant="primary"
                            >
                              Install
                            </ActionMenu.Button>
                            <ActionMenu.Overlay
                              aria-label={`Install ${agent.title} to your editor`}
                            >
                              <ActionMenu.Item as="a" href={installUrl(agent, false)}>
                                VS Code
                              </ActionMenu.Item>
                              <ActionMenu.Item as="a" href={installUrl(agent, true)}>
                                VS Code Insiders
                              </ActionMenu.Item>
                            </ActionMenu.Overlay>
                          </ActionMenu>
                          <Button
                            as="button"
                            variant="secondary"
                            onClick={() =>
                              void downloadFile(downloadUrl(agent), agent.filename)
                            }
                            aria-label={`Download ${agent.title} agent file`}
                            className={styles.iconButton}
                          >
                            <DownloadIcon />
                          </Button>
                          <Button
                            as="a"
                            href={agentSourceUrl(agent)}
                            variant="secondary"
                            aria-label={`View ${agent.title} agent on GitHub`}
                            className={styles.iconButton}
                          >
                            <MarkGithubIcon />
                          </Button>
                        </div>
                      </Box>
                    </Grid.Column>
                  ))}
                </Grid>
              </Box>
            </Box>

            {sortedAgents.length === 0 ? (
              <Box className={styles.emptyState}>
                <Text as="p" variant="muted">
                  No agents match your search and filters.
                </Text>
              </Box>
            ) : null}
          </Box>
        </Box>
      </Section>

      <div className={styles.rule} aria-hidden="true" />

      <Box className={styles.paginationRow}>
        <Stack direction="horizontal" justifyContent="center" padding="none">
          <Pagination
            className={styles.pagination}
            pageCount={pageCount}
            currentPage={page}
            onPageChange={(e, n) => {
              e.preventDefault();
              if (n === page) return;
              setCurrentPage(n);
              focusCatalogPage();
            }}
          />
        </Stack>
      </Box>

      <div className={styles.rule} aria-hidden="true" />

      <Box className={styles.ctaFrame}>
        <Section paddingBlockStart="none" paddingBlockEnd="none">
          <Box className={styles.ctaFrameInner}>
            <CTABanner align="center" backgroundColor="subtle">
              <CTABanner.Heading>
                Can&rsquo;t find the agent you need?
              </CTABanner.Heading>
              <CTABanner.Description>
                This library is community-built. Share an agent you use&mdash;or
                request one&mdash;to help developers ship faster with GitHub
                Copilot.
              </CTABanner.Description>
              <CTABanner.ButtonGroup>
                <Button as="a" href={CONTRIBUTE_URL}>
                  Submit an agent
                </Button>
                <Button as="a" href={REQUEST_URL}>
                  Request an agent
                </Button>
              </CTABanner.ButtonGroup>
            </CTABanner>
          </Box>
        </Section>
      </Box>
    </PageShell>
  );
}
