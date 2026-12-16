# Technique register

Numbers refer to the creative effects catalogue. Adaptations describe the implementation, not an imported library. In the evidence archive, F means final, O means flows and J means journeys. Phone, keyboard and reduced-motion controls use the same underlying actions. Motion is removed globally for reduced motion. No video, WebGL, tracking or third-party runtime was introduced.

| ID | Location and purpose | Fallback and evidence |
| --- | --- | --- |
| 112 | cover.css, full-height riverside cover with shadowed bank to carry the headline | Forest background and text persist. F/1440-top.png |
| 119 | cover.css and entry.js, recrop and stack the house above the title on phones, two-column caption at tablet size | Small print selected via srcset. F/390-top.png, 768-top.png |
| 052 | cover.css, tightly set roman and italic display lines with measured breaks | Responsive sizes and serif fallback. J/320-translated.png |
| 049 | cover.css, short masked reveal separates the two title phrases | Static lines with motion off. F/1440-top.png and motion frames |
| 039 | cover.css, native view timeline moves the valley behind the departing copy | Normal flow if unsupported. See motion checks |
| 064 | shell.ts, intentional scene selection connects morning production with evening use using a clipped reveal | Mobile recrop, immediate swap with motion off, error caption. F/390-dusk.png |
| 097 | mast always keeps safety and application entry accessible while reading | Compact phone header. F/390-system.png |
| 041 | reading line maps native page progress to a header rule | Omitted without scroll timeline support. F/1440-system.png |
| 048 | shell.ts, chapter markers follow the reading position while anchors remain usable | Direct links inside mobile disclosure. F/1440-system.png |
| 098 | shell.ts and cover.css, mobile menu opens, changes icon and restores focus with Escape | Static disclosure with reduced motion. F/390-menu.png |
| 109 | cover.html, asymmetric ruled list beside narrative, offset arched print opposite programme data | Both stack on mobile. F/1440-home.png |
| 034 | shell.ts and cover.css, task rows enter in reading order on first intersection | All visible initially without observer. J/1440-hover.png |
| 022 | cover.css, arrow and icon disc respond to pointer on task rows | Labels and icon persist on touch. J/1440-hover.png |
| 043 | cover.css, clipped scale reveal on arrival at the evening illustration | Static crop with motion off. F/390-home.png |
| 058 | cover.css, vertical provenance caption beside print preserves full image area | Main copy remains horizontal. F/1440-home.png |
| 007 | system.html, four SVG component hotspots with labels and active captions | Tappable and keyboard controls share the same state. F/390-night.png |
| 012 | system.css, day/night lighting switches roof panel emphasis and illuminated home | State labels and captions still explain the route. F/1440-night.png |
| 045 | system.css, directional dashes and finite pulses show source, storage and supply | Static arrows, offscreen pause. F/1440-system.png and motion checks |
| 095 | planner.html, original SVG ridge contours trace the shape of a sun-arc header | Decorative paths hidden from assistive tech. F/1440-energy.png |
| 116 | planner.css, ruled appliance catalogue aligns glyph, power rating and add affordance | Reflows for narrow touch screens. F/390-energy.png |
| 033 | planner.ts and workspace.css, focus-managed native dialog entrance and Escape | Instant dialog without motion. J/390-editor.png |
| Custom | planner.ts, quarter-hour range mirrored by a numeric override and live duty-cycle projection | Numeric fields and text output on every device. J/390-editor.png |
| Custom | planner.ts, SVG allowance arc caps at 100% while numbers quantify overage | Text and accessible status retain excess. J/1440-over.png |
| 029 | app.ts, native progress shows nonblank report fields, independent of validity and submission | Static value with motion off. O/assessment-validation-1440.png |
| 104 | planner.ts and report form, adjacent field errors with focus recovery | Error text independent of colour. O/assessment-validation-1440.png |
| 025 | results.ts, preserved and restyled true pending assessment skeleton | Stops on response or danger. O/retry-pending-768.png |
| 014 | workspace.css, moving submit fill tied to request state, repeats blocked | Status text stays visible. O/retry-pending-768.png |
| 106 | cover.html and report disclosures expose data, AI limits, energy details and supporting evidence in place | Native summary keyboard semantics. O/assessment-energy-1440.png |
| 099 | workspace.css, selected application tab underline with distinct current-state semantics | Static state remains on mobile. F/390-around-me.png |
| 120 | workspace.css, reflow forecast days from columns into rows and report workspace to single column | Measurements stay paired with dates. O/forecast-district-390.png |
