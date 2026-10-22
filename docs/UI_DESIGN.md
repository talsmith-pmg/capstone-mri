# Interface design notes

The October 2026 cleanup uses the appearance of a small scientific utility: ordinary system typography, white and grey surfaces, visible form borders, conventional buttons and a restrained blue accent. Colour in the preview continues to carry tract-orientation or mask information.

## Research and interpretation

Two practitioner critiques describe recurring defaults in generated sites: generic copy, decorative icons, rounded floating cards, badges, gradients and interchangeable typography/layouts. These are observations, not a measured ranking or a reliable way to identify AI authorship:

- Keith Loh, [20 Signs a Website Was Made by AI](https://scalr.sg/blog/20-signs-a-website-was-made-by-ai/), 7 October 2026.
- Joshua Snoddy, [Why Do AI-Generated Websites All Look the Same?](https://www.joshuasnoddy.com/blog/why-ai-websites-look-the-same/), 13 July 2026.

The stronger usability criterion comes from Nielsen Norman Group: remove irrelevant information while retaining the elements necessary for the task. Minimalism is not a reason to remove labels, useful controls or feedback. See Therese Fessenden, [Aesthetic and Minimalist Design](https://www.nngroup.com/articles/aesthetic-minimalist-design/), 24 January 2021. Sources accessed 22 October 2026.

## Applied changes

- Removed the decorative logo, numbered section overlines, uppercase branding, slogans, pill-shaped preview status and reassuring promotional copy.
- Replaced tinted cards, rounded panels and shadows with ordinary section dividers, a compact sidebar and square-edged controls.
- Kept a predictable hierarchy: Experiment, Preview, Results. Header links jump to each section on small screens.
- Collapsed loaded input paths and region definitions. Region summaries retain the name, input type and required/excluded status. New regions open for editing. Active numeric filters open on recipe load.
- Kept per-region selection, 3D view, mask opacity, MRI slices, processing status and primary result actions visible. Grouped brain and b0 visibility with their corresponding opacity sliders.
- Moved secondary run artifacts and UUIDs into native expandable sections. Download TRK remains visible. Scientific interpretation notes are expandable; unverified atlas-name mapping remains visible beside label selection.
- Kept native HTML controls, keyboard focus indicators, readable text contrast and descriptive labels. No web fonts, animation framework or frontend dependency was added.

The cleanup changes presentation and progressive disclosure, not selection rules, input validation, processing limits or scientific output formats. Existing data and saved runs are preserved.
