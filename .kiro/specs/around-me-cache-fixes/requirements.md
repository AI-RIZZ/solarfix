# Around me cache fixes

1. Serve fresh `/area` counts at the origin, CloudFront and browser. Refresh once after a shared report is accepted.
2. Serialize the selectors in fixed `lh`, `cell`, `district` order, omitting empty values. Retain longhouse preference where both location types are available.
3. Version the offline shell and serve navigations and versioned scripts and styles network-first. Exclude APIs.
4. Route recognized district codes to the district picker, migrate legacy saved values, and keep district codes out of longhouse share URLs and QR codes.

Use targeted edits and local tests. Deployment and live checks require separate approval.
