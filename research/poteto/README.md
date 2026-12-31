# @poteto post index

The index contains 61 public post IDs collected on 2026-12-31. It starts with links from two timeline pages and a public research note. The full history is pending.

## Read posts

From the repository root, use Python 3.9 or later.

```sh
python3 research/poteto/archive.py links
```

Open the links in X. The command lists them oldest first and needs no credentials.

## Populate and refresh the index

1. Set `X_BEARER_TOKEN` in your environment. Use an X developer app with access to full-archive search.
2. Run the sync command. The first run searches the full history.
3. Commit the updated `research/poteto/index.json` if you want to share the index through Git.

```sh
python3 research/poteto/archive.py sync
```

Each later run searches from one day before the last successful cutoff. The index retains unique IDs in chronological order. The cutoff advances only after all pages succeed. Use `sync --backfill` to search the full history again.

The search uses `from:poteto` and keeps replies and reposts where X returns them. Coverage depends on the posts X makes available through its API. This includes public posts that X has indexed. Deleted and protected posts can become unavailable. The Git index stores IDs so readers can retrieve the current material. X charges for API reads. [Full-archive search](https://docs.x.com/x-api/posts/search/introduction) · [X developer policy](https://docs.x.com/developer-terms/policy)

## Retrieve post data

Pass one or more indexed IDs to fetch selected posts. Omit IDs to fetch every indexed post. The command writes one JSON object per line. Each row has an ID, source URL, and availability flag. Retrieved rows include text and requested metadata.

```sh
python3 research/poteto/archive.py fetch 2126754224843473374
```

Use the same bearer token for post lookup. Keep retrieved text in your local working data. Commit only the index.

## Seed sources

- [Recent public posts](https://xitter.gq/poteto?filter=posts)
- [Earlier public posts](https://xitter.gq/poteto?cursor=DAAHCgABHZ5rQrT__-kLAAIAAAATMjEzMTE1MTExMjcyNDI1MDkwNAgAAwAAAAIAAA&filter=posts)
- [Public research note with source links](https://github.com/pkyanam/delusional-prompts/blob/main/references/poteto-notes.md)
