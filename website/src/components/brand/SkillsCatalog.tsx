import { ChevronDownIcon, CopyIcon, DownloadIcon, MarkGithubIcon } from "@primer/octicons-react";
import {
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
import React, { useMemo, useState } from "react";

import { PageShell } from "./PageShell";
import { useCatalogPageFocus } from "./useCatalogPageFocus";
import { CatalogSortControl, CATALOG_SORT_OPTIONS } from "./CatalogSortControl";
import { CatalogSearch } from "./CatalogSearch";
import {
  CatalogResourceSizeControl,
  CATALOG_RESOURCE_SIZE_OPTIONS,
  DEFAULT_CATALOG_RESOURCE_SIZE,
  type CatalogResourceSize,
} from "./CatalogResourceSizeControl";
import { SkillsIcon } from "./SkillsIcon";
import {
  daysSince,
  fileBuckets,
  fileBucketOf,
  matchesCatalogSearch,
  toggleValue,
  updatedBuckets,
  updatedBucketOf,
} from "./catalogFilters";
import { pageHref } from "./pageHref";
import { downloadFile } from "./resourceActions";
import type { SearchItem } from "./searchIndex";
import styles from "./styles/skills.module.css";

const CONTRIBUTE_URL =
  "https://github.com/github/awesome-copilot/blob/main/docs/README.skills.md#how-to-contribute";
const REQUEST_URL = "https://github.com/github/awesome-copilot/issues/new";

/** A skill record as emitted into public/data/skills.json. */
export type SkillItem = {
  id: string;
  title: string;
  description: string;
  assetCount: number;
  files: { path: string; name: string; size: number }[];
  lastUpdated: string;
};

const skillSourceUrl = (skill: SkillItem) =>
  `https://github.com/github/awesome-copilot/tree/main/skills/${skill.id}`;

const installCommand = (skill: SkillItem) =>
  `gh skills install github/awesome-copilot ${skill.id}`;

const downloadUrl = (skill: SkillItem) =>
  `https://raw.githubusercontent.com/github/awesome-copilot/main/skills/${skill.id}/SKILL.md`;

type FilterGroupId = "resources" | "files" | "updated";

const filterGroups: { id: FilterGroupId; label: string; options: string[] }[] = [
  {
    id: "resources",
    label: "Resources",
    options: ["Includes assets", "Instructions only"],
  },
  { id: "files", label: "Bundled files", options: fileBuckets.map((b) => b.label) },
  { id: "updated", label: "Last updated", options: updatedBuckets.map((b) => b.label) },
];

type FilterState = Record<FilterGroupId, string[]>;

const emptyFilters: FilterState = { resources: [], files: [], updated: [] };

type SortMode = "az" | "newest";

const resourceOf = (skill: SkillItem) =>
  skill.assetCount > 0 ? "Includes assets" : "Instructions only";

/**
 * Long facets collapse behind a "Show N more" toggle, matching the prototype's
 * extensions page. Real data produces far longer option lists than the
 * prototype's hardcoded arrays, so every catalog needs this.
 */
const FILTER_COLLAPSE_LIMIT = 10;

/**
 * The Skills catalog, ported from the design prototype's `skills.tsx`. The
 * prototype's hardcoded array is replaced by build-time data; the layout,
 * filters, and interactions are unchanged.
 */
export function SkillsCatalog({
  skills,
  searchIndex,
  contributorsTotal,
}: {
  skills: SkillItem[];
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
  >({ resources: false, files: false, updated: false });
  const toggleGroupExpanded = (groupId: FilterGroupId) => {
    setExpandedGroups((prev) => ({ ...prev, [groupId]: !prev[groupId] }));
  };
  const [copied, setCopied] = useState(false);
  const [copyError, setCopyError] = useState(false);
  const copyTimer = React.useRef<number | undefined>(undefined);

  React.useEffect(
    () => () => window.clearTimeout(copyTimer.current),
    [],
  );

  const copyInstall = async (skill: SkillItem) => {
    setCopyError(false);
    try {
      await navigator.clipboard.writeText(installCommand(skill));
    } catch {
      setCopyError(true);
      return;
    }
    setCopied(true);
    window.clearTimeout(copyTimer.current);
    copyTimer.current = window.setTimeout(() => setCopied(false), 2000);
  };

  const sortedSkills = useMemo(() => {
    const filtered = skills.filter((skill) => {
      const resourcesOk =
        filters.resources.length === 0 ||
        filters.resources.includes(resourceOf(skill));
      const filesOk =
        filters.files.length === 0 ||
        filters.files.includes(fileBucketOf(skill.files.length));
      const updatedOk =
        filters.updated.length === 0 ||
        filters.updated.includes(updatedBucketOf(daysSince(skill.lastUpdated)));
      return resourcesOk && filesOk && updatedOk && matchesCatalogSearch(query, [
        skill.title, skill.id, skill.description, ...skill.files.map((file) => file.name),
      ]);
    });
    if (sortMode === "newest") {
      filtered.sort((a, b) => daysSince(a.lastUpdated) - daysSince(b.lastUpdated));
    } else {
      filtered.sort((a, b) => a.title.localeCompare(b.title));
    }
    return filtered;
  }, [skills, filters, sortMode, query]);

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
    filters.resources.length + filters.files.length + filters.updated.length;
  const hasActiveFilters = activeFilterCount > 0;
  const pageCount = Math.max(1, Math.ceil(sortedSkills.length / pageSize));
  const page = Math.min(currentPage, pageCount);
  const visibleSkills = sortedSkills.slice((page - 1) * pageSize, page * pageSize);

  return (
    <PageShell
      styles={styles}
      currentPage="skills"
      searchIndex={searchIndex}
      contributorsTotal={contributorsTotal}
      searchAriaLabel="Search skills"
    >
      <Box className={clsx(styles.hero, "heading-texture")}>
        <div className={styles.heroInner}>
          <span className={styles.heroIcon} aria-hidden="true">
            <SkillsIcon size={36} />
          </span>
          <Heading as="h1" size="3" className={styles.heroHeading}>
            Skills
          </Heading>
          <Text as="p" size="300" variant="muted" className={styles.heroText}>
            Self-contained agent skills that bundle instructions and resources —
            contributed and curated by the community to extend GitHub Copilot.
          </Text>
        </div>
      </Box>

      <Section id="catalog" tabIndex={-1} paddingBlockStart="none" paddingBlockEnd="none">
        <Box className={styles.catalog}>
          <aside className={styles.filterNav} aria-label="Filter skills">
            <button
              type="button"
              className={styles.filterToggle}
              aria-expanded={mobileFiltersOpen}
              onClick={() => setMobileFiltersOpen((open) => !open)}
            >
              <span>Filters{hasActiveFilters ? ` (${activeFilterCount})` : ""}</span>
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
                category="skills"
                value={query}
                count={sortedSkills.length}
                onChange={(value) => {
                  setQuery(value);
                  setCurrentPage(1);
                }}
              />
              <CatalogSortControl
                ariaLabel="Sort skills"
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
                ariaLabel="Skills per page"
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
                  {visibleSkills.map((skill) => (
                    <Grid.Column
                      key={skill.id}
                      span={{ xsmall: 12, medium: 6, large: 6 }}
                      className={styles.col}
                    >
                      <Box className={clsx(styles.item, styles.itemHover)}>
                        <Card
                          href={pageHref(`skill/${skill.id}`)}
                          fullWidth
                          ctaVariant="none"
                          backgroundColor="none"
                          className={styles.card}
                        >
                          <Card.Heading as="h2">{skill.title}</Card.Heading>
                          <Card.Description>
                            <span className={styles.cardDescText}>
                              {skill.description}
                            </span>
                          </Card.Description>
                        </Card>
                        <div className={styles.cardActions}>
                          <Button
                            variant="primary"
                            hasArrow={false}
                            leadingVisual={CopyIcon}
                            onClick={() => copyInstall(skill)}
                          >
                            Copy install
                          </Button>
                          <Button
                            as="button"
                            variant="secondary"
                            onClick={() =>
                              void downloadFile(downloadUrl(skill), "SKILL.md")
                            }
                            aria-label={`Download ${skill.title} skill file`}
                            className={styles.iconButton}
                          >
                            <DownloadIcon />
                          </Button>
                          <Button
                            as="a"
                            href={skillSourceUrl(skill)}
                            variant="secondary"
                            aria-label={`View ${skill.title} skill on GitHub`}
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

            {sortedSkills.length === 0 ? (
              <Box className={styles.emptyState}>
                <Text as="p" variant="muted">
                  No skills match your search and filters.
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
                Can&rsquo;t find the skill you need?
              </CTABanner.Heading>
              <CTABanner.Description>
                This library is community-built. Share a skill you use&mdash;or
                request one&mdash;to help developers ship faster with GitHub
                Copilot.
              </CTABanner.Description>
              <CTABanner.ButtonGroup>
                <Button as="a" href={CONTRIBUTE_URL}>
                  Submit a skill
                </Button>
                <Button as="a" href={REQUEST_URL}>
                  Request a skill
                </Button>
              </CTABanner.ButtonGroup>
            </CTABanner>
          </Box>
        </Section>
      </Box>

      <div
        className={styles.toast}
        role={copyError ? "alert" : "status"}
        aria-live={copyError ? "assertive" : "polite"}
        data-visible={copied || copyError ? "true" : undefined}
      >
        {copyError
          ? "Unable to copy install command. Please try again."
          : "Install command copied!"}
      </div>
    </PageShell>
  );
}
