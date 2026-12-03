import { SearchIcon, XIcon } from "@primer/octicons-react";
import { useRef } from "react";

import styles from "./styles/catalog-search.module.css";

export function CatalogSearch({
  category,
  value,
  count,
  onChange,
}: {
  category: string;
  value: string;
  count: number;
  onChange: (value: string) => void;
}) {
  const inputRef = useRef<HTMLInputElement>(null);

  return (
    <>
      <div className={styles.search}>
        <SearchIcon aria-hidden="true" />
        <input
          ref={inputRef}
          type="search"
          aria-label={`Search ${category} catalog`}
          placeholder={`Search ${category}`}
          value={value}
          onChange={(event) => onChange(event.currentTarget.value)}
        />
        {value && (
          <button
            type="button"
            aria-label={`Clear ${category} search`}
            onClick={() => {
              onChange("");
              inputRef.current?.focus();
            }}
          >
            <XIcon aria-hidden="true" />
          </button>
        )}
      </div>
      <span className={styles.srOnly} role="status" aria-atomic="true">
        {count} {category} {count === 1 ? "result" : "results"}
      </span>
    </>
  );
}
