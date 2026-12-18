# Relay design system

## Purpose

Relay's interface is an operations console, not a marketing dashboard. It should feel precise, calm, and fast to scan. Information density is welcome when hierarchy, spacing, and status semantics remain clear.

The design language begins in Phase 1 and applies to all later routes. Components are introduced only when a real screen needs them.

## Design direction

The subject is distributed execution control: work moving safely through a system. The interface should make that system feel observable rather than ornamental.

### Palette

Semantic values are implemented as CSS custom properties. The source values are:

| Role | Dark source | Light source | Purpose |
| --- | --- | --- | --- |
| Midnight | `#080e1a` | `#f4f7fb` | Page background. |
| Deep surface | `#0d1624` | `#ffffff` | Primary work surface. |
| Raised surface | `#111d2e` | `#eaf0f7` | Secondary grouping and hover surface. |
| Cloud text | `#e7eef8` | `#152235` | Primary text. |
| Muted text | `#8fa2bb` | `#53657c` | Supporting text. |
| Mint | `#4fd1a5` | `#0f9f75` | Primary action and healthy emphasis. |
| Blue | `#75a7ff` | `#2563c9` | Information and selection. |
| Amber | `#e8ad4a` | `#a96400` | Warning and degraded state. |
| Coral | `#f2777a` | `#c83c48` | Failure and destructive emphasis. |

Production CSS uses perceptual color values where browser support permits. Contrast is validated against actual rendered themes rather than inferred from these hex references.

Mint is reserved for user intent and healthy system signals. Blue carries informational structure. Amber and coral are never decorative.

### Typography

- **Inter** is the interface face for navigation, prose, labels, and controls.
- **JetBrains Mono** is reserved for identifiers, timestamps, durations, payloads, and other technical values where character alignment matters.
- Body copy uses a 1.5 line height and a maximum measure below 80 characters.
- Display text is not excessively large. Operational screens favor clear hierarchy over oversized headings.
- Font weight communicates emphasis sparingly: 400 for body, 500 for controls, 600 for headings and selected states.

### Layout concept

Desktop uses a stable left navigation rail, a slim top context bar, and one main work surface. Content aligns to a consistent left edge rather than centering arbitrary panels.

```text
+----------------+--------------------------------------------------+
| Relay          | Control plane / context              Theme    |
|                |--------------------------------------------------|
| Overview       | System overview                        Live      |
| Queues         |                                                  |
| Jobs           | Control plane          Service health            |
| Workers        |-------------------+------------------------         |
| Workflows      | API               PostgreSQL       Online      |
| Schedules      | Relay API         Redis             Online      |
| Analytics      |                                                   |
| Logs           | Foundation boundary                         |
| Settings       | Phase 1 / infrastructure details               |
+----------------+--------------------------------------------------+
```

Below the navigation breakpoint, navigation becomes a dismissible drawer. The top context bar remains compact and the service-health region stacks without horizontal scrolling.

### Distinctive elements

The memorable element is a **live control-plane signal rail**: a narrow, restrained status line connects service identity to real dependency state. It represents the actual path through Relay's system instead of decorating the page with charts or activity that does not exist.

The rest of the interface remains quiet: structural borders, modest radii, no ornamental gradients, and no repeated floating-card grid. Data views can use cards where they improve grouping, but status rows should remain rows.

### Design-plan review

An early concept used a conventional KPI card grid with mint, blue, amber, and coral tiles. That pattern was rejected because it would imply four headline metrics before the job engine exists and would make the first screen look like a generic SaaS template.

The revised plan uses one system overview and one live service-health rail. Color appears only where it carries state. Motion is limited to user-triggered theme changes, drawer movement, and health refresh indication.

## Theme behavior

- Dark is the default.
- Light, dark, and system preferences are available.
- The selected preference persists locally.
- Theme initialization occurs before hydration to avoid a flash.
- Every semantic token has an explicit light-theme value.
- System preference changes update the theme without requiring a reload.

## Token architecture

Tokens follow three levels:

```text
Brand values -> semantic purpose -> component use
```

Semantic tokens include:

- `background`, `foreground`
- `surface`, `surface-raised`
- `muted`, `muted-foreground`
- `border`, `input`, `ring`
- `primary`, `primary-foreground`
- `secondary`, `secondary-foreground`
- `info`, `info-foreground`
- `success`, `success-foreground`
- `warning`, `warning-foreground`
- `destructive`, `destructive-foreground`
- `chart-*` for later data visualization

Spacing uses the standard four-pixel Tailwind rhythm. Radii are restrained: 6 pixels for controls, 10 pixels for panels, and full radii only for compact status pills.

Motion uses 120–220 millisecond transitions and respects `prefers-reduced-motion`.

## Status semantics

| Status | Visual treatment | Required text |
| --- | --- | --- |
| Healthy / online | Mint icon and text | Explicit state name. |
| Starting / checking | Blue or muted indicator | Current action. |
| Degraded / warning | Amber icon and text | Specific condition. |
| Failed / offline | Coral icon and text | Specific failure and recovery hint where known. |
| Unknown / unavailable | Muted dashed indicator | Data was not available. |

Color never carries meaning alone. Unknown is not the same as healthy, and an unavailable API is not rendered as zero activity.

## Component foundations

Phase 1 establishes only:

- Button variants: primary, secondary, ghost, and danger.
- Card and panel surfaces.
- Badge for compact technical state.
- Theme control.
- Service-health row.
- Application shell and navigation.

Additional components are added with the screens that require them. Large generic component catalogs are discouraged.

## Data visualization

Apache ECharts will be introduced with real Analytics data.

- Every series and axis has explicit units.
- Charts distinguish zero, unavailable, and no data.
- Time ranges are shown in the control and chart.
- Mint, blue, amber, and coral have semantic series roles rather than arbitrary rotation.
- Aggregations and refresh times are visible.
- A chart never substitutes for a readable table when exact values matter.

## Workflow visualization

React Flow will be introduced with real workflow definitions.

- Node colors express execution state, not decoration.
- Edges show dependency direction and blocked state.
- The graph has a keyboard-accessible list or table alternative.
- Layout is deterministic to prevent visual churn between refreshes.
- Large workflows are virtualized or progressively revealed.

## Accessibility

Relay targets WCAG 2.2 AA.

- All interactive elements are keyboard reachable with visible focus.
- Navigation landmarks and page headings are semantically correct.
- Status icons are hidden from assistive technology when adjacent text conveys the state.
- Motion respects reduced-motion preferences.
- Touch targets are at least 44 by 44 pixels where practical.
- Text and meaningful controls meet contrast requirements in both themes.
- Tables have headers, sensible reading order, and horizontal overflow contained within their region.
- Loading, empty, error, and stale states are announced where appropriate.

## Content rules

- Use sentence case and direct verbs.
- Say “Redis is unreachable”, not “An error occurred”.
- Explain what the user can do when an action fails.
- Never invent activity, counts, latencies, or success rates.
- Use monospace only for values where it aids scanning.
- Avoid filler, celebration copy, and generic dashboard adjectives.
