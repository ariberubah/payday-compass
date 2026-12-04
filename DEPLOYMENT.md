# GitHub Pages deployment

Public repository: https://github.com/ariberubah/payday-compass

Public demo: https://ariberubah.github.io/payday-compass/

Pages source: `main`, `/docs`. Public prices and invoice calculations run in the
browser. No keys, custodial wallet, database, signing service or paid hosting.
Only clicking the wallet-address button requests an optional wallet connection.

Staging checks include live prices, IDR quotes, both token formats, invalidation
after edits and example-address invoice exports. The Python server is separate
and still restricted to localhost. Never expose it by weakening its origin checks.

Unpublish the demo without deleting source code:

```bash
gh api --method DELETE repos/ariberubah/payday-compass/pages
```

Restore by enabling branch Pages with `main` and `/docs`. For code rollback, create
a new revert commit and push, then verify the Pages build and live invoice flow.
