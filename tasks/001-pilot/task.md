# Equipment slug pilot

## Brief

Generate a slug from a string used as an equipment name. Convert ASCII letters to lowercase, keep ASCII digits, and turn each run of other characters into a single separator between groups. A name with no ASCII letters or digits returns an empty string. Keep the existing function and export.

The regression cases are in `pilot/equipment-slug.test.cjs`. The implementation assignment is limited to `pilot/equipment-slug.cjs`.

## Status

Pending architecture and baseline verification.
