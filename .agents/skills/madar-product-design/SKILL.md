---
name: madar-product-design
description: Design and implement premium Arabic RTL MADAR product interfaces using approved Figma references, shared design tokens, accessible components and visual acceptance gates. Use for any screen, UX, styling, component, theme or design-to-code work in MADAR.
---
# MADAR product design — ORBIT v2 candidate
Design first. Do not interpret a functional dashboard as a visual design. Never call unreviewed work premium or approved.

1. Identify the role, real task, essential data and actions, edge states and desktop/mobile differences from the existing code. Preserve access control, accounting, GPS and workflows. No unrelated refactor.
2. Read `references/product-design.md` and the project `design/tokens.json`. Use the Figma frames linked there as candidate visual references, not authorization to ship them. If Figma cannot be accessed, report that; do not invent a design approval.
3. For a new or materially changed screen, produce a visual design in Figma first (or a clearly labeled visual candidate if Figma is unavailable). Present desktop and mobile views with realistic Arabic data. Obtain explicit visual approval before implementing the production interface. For approved screens, use the approved node URL and implement against it. Work on an isolated branch; do not merge automatically.
4. Use existing application stack and reusable components. Adopt semantic tokens, no ad hoc hex colors, no arbitrary gradients/shadows, no repeated card grids as the default. Use layout primitives and purposeful typography. Never replace the functional UI with a screenshot. Keep all text selectable and controls accessible.
5. Implement all relevant normal/hover/focus/disabled/loading/error/empty states. For mobile, minimum 44 CSS px interaction targets. Use native buttons/inputs, visible focus and meaningful accessible names; preserve RTL direction and isolate numeric identifiers and mixed-script text. Honor reduced motion.
6. Run existing functional tests and screenshot the actual rendered screen with representative data at 1440×960, 1280×800, 390×844 and 360×800. Check light and dark, overflow, Arabic clipping, interaction, contrast and keyboard navigation. Compare to approved Figma design, fix material differences, rerun only affected checks. Do not substitute a screenshot of the design for evidence of running code. If a tool or data is unavailable, report the missing check.
7. Deliver changed files, actual screenshot paths, test results, deviations, unresolved limitations and rollback instructions. Do not claim success without evidence. Preserve approved versions and do not rebuild the same work each session.
