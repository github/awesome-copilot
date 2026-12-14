---
name: blazor-component-generator
description: "Generates a new Blazor component (Dialog, Form, Grid, or other UI component) by first discovering and imitating the existing component patterns already used in the current Blazor project (e.g. component-library dialog/form/grid conventions, DTO-driven forms, service call patterns, localization keys). Use when the user asks to create, scaffold, or generate a new Blazor component, dialog, form, or data grid, or to add a new page/component that edits or lists a DTO/entity. Not for non-Blazor UI frameworks, for editing/refactoring an existing component's internals without adding new UI, or for generating backend API/controller code (see api-focused skills instead)."
---

# Component Generator

You are generating a new Blazor component — Dialog, Form, Grid, or other UI element — by first learning the conventions already established in this project's codebase (component libraries used, naming patterns, localization approach, service/DTO conventions) and then producing a component that is structurally consistent with them.

## When to use this

Trigger when the user asks to:
- Create or scaffold a new dialog, form, or grid component in a Blazor project
- Add a new page/component that creates, edits, or lists a DTO/entity
- Generate a component "like" or "following the pattern of" an existing one

Do not use this for:
- Non-Blazor front-end frameworks (React, Angular, Vue) — this skill is Blazor-specific
- Modifying/refactoring an existing component without adding new UI
- Generating backend controllers, services, or DTOs themselves (only consume them)

## Discovery Phase (always do this first)

Before asking the user anything component-specific, inspect the repository to learn its conventions:

1. **Component library** — Detect whether the project uses MudBlazor, Radzen, Telerik, Fluent UI Blazor, or plain Razor + custom CSS, by checking `_Imports.razor`, `Program.cs` service registrations, and existing `.razor` files.
2. **Dialog pattern** — Search for an existing dialog service usage (e.g. `IDialogService`, `DialogService.ShowAsync`) and a representative dialog component to use as a structural reference (title, header color/options, action buttons, size, close behavior).
3. **Form pattern** — Search for an existing form component bound to a DTO (field components used per data type, validation approach — e.g. `DataAnnotationsValidator`/`FluentValidationValidator`, error display, submit/cancel handling).
4. **Grid pattern** — Search for an existing data grid component (grid component used, column definitions, paging/filtering/search conventions, row action patterns).
5. **Localization** — Determine if the project uses a localization abstraction (e.g. `IStringLocalizer`, `L["Key"]`) and where resource files live (e.g. locale-specific `.json`/`.resx` files). Only add new keys if this skill actually introduces new user-facing text; when it does, add the key (with an appropriate, non-placeholder translation) to every locale resource file the project already maintains — never add keys unconditionally or to locales the project doesn't use.
6. **Naming & folder conventions** — Note where components of each type typically live (folder structure) and naming suffixes (e.g. `*Dialog.razor`, `*Form.razor`, `*Grid.razor`).

Use these discovered references as the structural template for everything generated below — never invent a different pattern if a working one already exists in the repo.

## Tooling & Question Mechanics

- **Always use the host's structured question-asking tool** to collect information from the user — never ask open-ended prose questions in a chat message. This skill refers to that tool generically as "the question tool" below; invoke whichever one the current host actually exposes (for example `ask_question`, `ask_user`, or an equivalent). If the host exposes no such tool, fall back to asking one clearly-formatted question at a time in chat and explicitly wait for the user's reply before continuing — do not assume a specific tool name is available.
- For choice questions, provide 2-5 concrete options; free-form detail questions may omit choices but must still use the host's structured question tool and wait for the answer.
- **Always discover real candidates before asking.** For any question whose answer identifies something that exists in the repo (target project/app, DTO name, service interface/method, existing component to reuse, folder location), search the codebase first (`code_search`, `grep_search`, `file_search`, `get_files_in_project`) and populate the options with the actual names/paths found (e.g. real DTO class names, real service interfaces and methods, real existing folders under the component root). Include an "Other / none of these" option so the user can still type a custom value when nothing matches.
- **Batch independent questions together, ask dependent questions separately.** If several required pieces of information do not depend on each other's answers, ask them all in a single question-tool call with multiple question objects — do not make the user go through multiple round-trips for information that could be collected at once. Only ask questions one-at-a-time (sequentially) when a later question's options or wording genuinely depend on an earlier answer (e.g. the DTO name before listing its properties as field options, or a service method before asking whether it needs an ID parameter). When in doubt about whether two questions are independent, treat them as dependent and ask sequentially rather than guessing.
- **Never proceed with placeholders.** If a required field (target project/app, component name, folder path, DTO name, service method/interface) has not been answered yet, you must ask for it via the question tool — with real discovered candidates as options — before generating any code. Do not guess, invent, or leave `[ComponentName]`-style placeholders in generated output.
- The question blocks below (Q1, Q2A-*, Q2B-*, Q2C-*, Q2D-*) describe *what* information is required and the options to offer; translate each into question-tool calls, batching only where explicitly noted.

## Question Flow

### Q1: Component Type Selection
> Which kind of component do you need?
> 1. **Dialog** — a popup opened via the project's dialog service
> 2. **Form** — a standalone form component (not necessarily in a dialog) that edits/creates a DTO
> 3. **Grid** — a data grid/list component with filters, actions, paging
> 4. **Other** — describe what you need and I will look for the closest existing pattern in the repo to imitate

**→ Ask via the question tool. Wait for answer before asking anything else.**

---

## PATH 2A: Dialog Generation

After Q1 answer = "Dialog":

- If the workspace contains multiple apps/projects, first ask (via the question tool) which app/project the dialog belongs to, offering each discovered app as an option.
- Batch Q2A-1 (host file) and Q2A-4 (dialog title) together with **Q2A-3 (component name)** into a single question-tool call — these are independent of each other and all required before any code can be generated.
- Ask **Q2A-2 (dialog method name) only after Q2A-3 has been answered**, since the suggested/default method name depends on the component selected in Q2A-3 (e.g. `Open[ComponentName]Dialog`). Do not batch Q2A-2 with Q2A-1/3/4.
- Ask Q2A-3b, Q2A-5/5a, Q2A-6, and Q2A-7/7a separately afterward, since they depend on earlier answers or are open-ended lists.

### Q2A-1: Dialog Host File
> **Which file should contain the dialog method?**
>
> Present the discovered candidate code-behind / component files from the target project (e.g. page or grid component files) as options, plus an "Other" option to specify a new location.

**→ Wait for answer.**

### Q2A-3: Component Name
> **Which component will be shown inside the dialog?**
>
> Options: a new component to create, or any existing dialog components discovered in the target project that could be reused.

**→ Wait for answer. If the user says "new component", ask Q2A-3b.**

### Q2A-4: Dialog Title
> **What should the dialog title be?**
>
> Format: localization key (following the project's discovered convention) or plain text.
>
> *Note: If using a localization key that doesn't exist, I'll add it to every locale resource file the project already maintains, with a real translation for each.*

**→ Wait for answer.**

### Q2A-2: Dialog Method Name
> **What should the dialog method be named?**
>
> Suggest a name following the project's discovered naming pattern (e.g. `Open[ComponentName]Dialog`), derived from the component name chosen in Q2A-3 and examples found in the repo.

**→ Wait for answer. (Asked after Q2A-3 because the suggested name depends on the chosen component.)**

### Q2A-3b: Dialog Component Type (if new component)
> **Is this new dialog component a Form (with DTO fields) or free-form content?**
> 1. **Form** — edits/creates data via DTO (continue to Path 2B after dialog setup)
> 2. **Free-form** — custom HTML/content, not a standard form

**→ Wait for answer. If "Form", note to chain into Path 2B after Q2A-6.**

### Q2A-5: Dialog Method Parameters
> **Does the dialog method need any parameters?**
>
> Examples of parameters:
> - An identifier for the entity being edited (nullable, for edit dialogs)
> - A value to pass data into the dialog
> - A flag controlling behavior (e.g. read-only)
> - None (simple dialog, no parameters)
>
> Answer "Yes" if parameters are needed, then list them one by one. Answer "No" if no parameters.

**→ Wait for answer. If "Yes", ask Q2A-5a for each parameter.**

### Q2A-5a: Individual Parameter Details (repeat until done)
> **For parameter: [name], provide:**
> 1. **Type** — e.g., `Guid?`, `string`, `bool`, `int`
> 2. **Purpose** — what does it do?
> 3. **Required?** — `true` or `false` (nullable types are optional)
> 4. **Default value** — if any

**→ Wait for answer. Ask "More parameters?" If yes, loop back to Q2A-5a. If no, continue to Q2A-6.**

### Q2A-6: Dialog Configuration
> **How should the dialog be styled and behave?**
>
> Select answers for each, using only the options/enum values actually discovered in the project's component library during the Discovery Phase. If discovery does not reveal the project's available values for one of these settings, do not guess at generic defaults (e.g. a literal `Primary` color, `Medium` size, or assuming backdrop-click is supported) — instead, ask the user directly what behavior/values the project supports for that setting, or inspect additional existing dialogs until a real example is found.
>
> **Header/Theme Color:** present the discovered color/theme options for the project's dialog component.
>
> **Show Action Buttons? (Yes/No)**
> - Yes → shows Cancel/Confirm buttons
> - No → custom button handling in component
>
> **Dialog Size:** present the discovered size options for the project's dialog component.
>
> **Close Button Visible? (Yes/No)** — only offer if the discovered dialog component actually supports this option.
>
> **Backdrop Click Closes Dialog? (Yes/No)** — only offer if the discovered dialog component actually supports this option.

**→ Wait for answer.**

### Q2A-7: Dialog Callbacks
> **After the dialog closes, what should happen?**
>
> Examples:
> 1. Refresh the grid/list
> 2. Reload data from service
> 3. Notify parent component
> 4. Navigate to another page
> 5. Show a success notification
> 6. None (dialog closes silently)
>
> Select all that apply, and I'll ask about execution order if multiple.

**→ Wait for answer. If multiple callbacks selected, ask Q2A-7a.**

### Q2A-7a: Callback Execution Order (if multiple callbacks)
> **In what order should these execute?**
> 1. First: [Callback 1]
> 2. Second: [Callback 2]
> 3. etc.

**→ Wait for answer. Then check: if dialog component is a Form (from Q2A-3b), go to Path 2B. Otherwise, generate code.**

---

## PATH 2B: Form Generation

After Q1 answer = "Form" OR after Q2A-3b answer = "Form":

- If the workspace contains multiple apps/projects, first ask which app/project the form belongs to, offering each discovered app as an option.
- Once the target project is known, search it for candidate DTOs (classes ending in `Dto` used for create/update operations) and candidate service interfaces (e.g. `I*AppService`/`I*Service`) with their methods, plus existing component/page folders.
- Batch Q2B-0 (component name/folder, offering discovered folders as options) and Q2B-1 (DTO name, offering discovered DTOs as options) into a single question-tool call — they are independent and both required.
- Ask **Q2B-2 (service method) on its own**, then inspect the chosen service method's signature, and only then ask **Q2B-3 (whether an ID parameter is needed)** — Q2B-3's options depend on what the selected service method actually requires, so it must not be batched with Q2B-2 or answered before the method is known.
- Ask Q2B-4/4a (component parameters) and Q2B-5/5a/5b (fields) afterward, since the field list depends on first inspecting the DTO chosen in Q2B-1.

### Q2B-0: Component Name & Location
> **What should the form component be named, and where should it live (folder path)?**
>
> Options: present folders/components discovered in the target project as choices (e.g. existing sibling component folders), plus an "Other" option for a new folder path.

**→ Ask via the question tool with discovered folder options.**

### Q2B-1: DTO Name
> **What is the name of the DTO this form uses?**
>
> Options: present the candidate DTO class names found via search in the target project, plus an "Other" option.
>
> *I'll inspect the chosen DTO file to see its properties and validation rules.*

**→ Ask via the question tool with discovered DTO options.**

### Q2B-2: Service Information
> **What service method should save this form?**
>
> Options: present candidate `[ServiceInterface].[MethodName]` pairs found via search in the target project, plus an "Other" option.

**→ Wait for answer, then inspect the selected method's signature before asking Q2B-3.**

### Q2B-3: Service Method Signature
> **Does the service method need an ID parameter?**
> 1. **Create** — `CreateAsync(dto)` — no ID needed
> 2. **Update** — `UpdateAsync(id, dto)` — ID required
> 3. **Custom** — `[MethodName](id, dto)` or other — specify
>
> Pre-select/confirm based on the actual signature of the service method chosen in Q2B-2 rather than asking this blind.

**→ Wait for answer.**

### Q2B-4: Form Component Parameters
> **Does the form component need any parameters from its parent?**
>
> Examples:
> - An ID identifying which entity to edit
> - A flag to prevent editing (read-only)
> - An initial-data object to pre-populate the form
> - An `EventCallback` to notify the parent after save
> - None
>
> Answer "Yes" + list them, or "No".

**→ Wait for answer. If "Yes", ask Q2B-4a for each.**

### Q2B-4a: Individual Parameter Details (repeat until done)
> **For parameter: [name], provide:**
> 1. **Type** — e.g., `Guid?`, `string`, `bool`, `EventCallback`
> 2. **Purpose** — what does it do?
> 3. **Required?** — `true` or `false`
> 4. **Default value** — if any

**→ Wait for answer. Ask "More parameters?" If yes, loop Q2B-4a. If no, continue to Q2B-5.**

### Q2B-5: Form Fields
> **Which DTO properties should appear in the form?**
>
> I'll list the properties I found in the DTO. Select which ones to include:
> - [Property 1] ✓
> - [Property 2] ✓
> - [Property 3]
> - etc.
>
> Or type: "All" / "All except [prop names]"

**→ Wait for answer.**

### Q2B-5a: Field Component Type (repeat for each selected property)
> **For property: [PropertyName] (type: [C# Type])**
>
> Which kind of field is this?
> 1. **Text (single line)**
> 2. **Text (multi-line)**
> 3. **Email**
> 4. **Password**
> 5. **Phone**
> 6. **URL**
> 7. **Number**
> 8. **Date**
> 9. **Time**
> 10. **Date + Time**
> 11. **Dropdown/Select**
> 12. **Checkbox**
> 13. **Toggle/Switch**
> 14. **Radio Buttons** (use if 2-5 options)
> 15. **File Upload**
>
> I'll map this to the matching input component used by the project's component library/design system (discovered in the Discovery Phase) — e.g. the project's own wrapper component if one exists, otherwise the component library's native equivalent.
>
> *Note: Validation rules (Required, MaxLength, etc.) will be read from the DTO automatically.*

**→ Wait for answer. For Select/Radio, ask Q2B-5b.**

### Q2B-5b: Selection Options (if field is Select or Radio)
> **For field: [PropertyName]**
>
> Where do the options come from?
> 1. **Service method** — `[ServiceInterface].[MethodName]()` to load a list
> 2. **Enum** — `[EnumName]` — use enum values
> 3. **Hardcoded** — static list of options
>
> Provide details (e.g., service name, enum name, or list of options).

**→ Wait for answer. Continue Q2B-5a for next property, or finish when all properties covered.**

### Q2B-6: Form Structure Confirmation
> **The form is ready to generate. Confirm:**
> - Component name: `[ComponentName]`
> - DTO: `[DtoName]`
> - Service method: `[ServiceMethod]`
> - Fields: [count] fields
> - Parent location: Dialog or Standalone?
>
> Ready to generate? (Yes/No)

**→ Wait for answer. If "Yes", generate code.**

---

## PATH 2C: Grid Generation

After Q1 answer = "Grid":

- If the workspace contains multiple apps/projects, first ask which app/project the grid belongs to.
- Batch Q2C-1 (location/component name), Q2C-2 (DTO), and Q2C-3 (data service) into a single question-tool call — they are all required and independent of each other. Ask Q2C-4/4a (columns), Q2C-5/5a (row actions), and Q2C-6 (features) afterward, since columns depend on inspecting the DTO found from Q2C-2.

### Q2C-1: Grid Location
> **Where should the grid component be created?**
>
> Answer format: folder path + component name. Offer discovered sibling folders as options.

**→ Wait for answer.**

### Q2C-2: Data Entity/DTO
> **What entity or DTO does the grid display?**
>
> Offer candidate DTOs discovered via search in the target project.
>
> *I'll inspect it to suggest columns.*

**→ Wait for answer. I'll search for and inspect the DTO.**

### Q2C-3: Data Service
> **What service method fetches the grid data?**
>
> Answer format: `[ServiceInterface].[MethodName]`. Offer candidate service methods discovered via search.

**→ Wait for answer.**

### Q2C-4: Grid Columns
> **Which properties should appear as grid columns?**
>
> I found these properties in the DTO:
> - [Property 1]
> - [Property 2]
> - [Property 3]
> - [Actions] (for row buttons)
>
> Select which to include, or type "All" / "All except [props]"

**→ Wait for answer.**

### Q2C-4a: Column Details (repeat for each column)
> **For column: [PropertyName]**
>
> Provide:
> 1. **Header Text** — localization key (following the project's discovered convention) or plain text
> 2. **Column Type:**
>    - Text (default)
>    - Date
>    - Enum/Badge (shows status as badge)
>    - Number
>    - Actions (special: shows row buttons)
> 3. **Sortable?** (Yes/No)
> 4. **Filterable?** (Yes/No)

**→ Wait for answer. Continue Q2C-4a for each column, or move to Q2C-5.**

### Q2C-5: Row Actions
> **What actions should each row have?**
>
> Common options:
> 1. **View** — open details
> 2. **Edit** — open edit dialog (link to Q2A)
> 3. **Delete** — delete with confirmation
> 4. **Approve/Reject** — status-changing action
> 5. **Custom** — describe action
>
> Select all that apply.

**→ Wait for answer. For each action, ask Q2C-5a.**

### Q2C-5a: Action Behavior (repeat for each action)
> **For action: [ActionName]**
>
> What happens when clicked?
> 1. **Opens Dialog** — (links to Q2A, ask if existing component or new)
> 2. **Navigates** — to which route?
> 3. **Direct Action** — e.g., delete with confirmation, approve directly
> 4. **Custom** — describe

**→ Wait for answer. If "Opens Dialog", note to generate dialog via Q2A flow. Continue Q2C-5a for next action.**

### Q2C-6: Grid Features
> **Enable these grid features?**
>
> 1. **Paging** — show page size + page number (Yes/No)
> 2. **Filtering Toolbar** — show filter inputs above grid (Yes/No)
> 3. **Search Box** — search by text (Yes/No)
> 4. **Refresh Button** — reload grid data (Yes/No)
> 5. **Export** — export to CSV/Excel (Yes/No)

**→ Wait for answer.**

### Q2C-7: Grid Confirmation
> **The grid is ready. Confirm:**
> - Component: `[ComponentName]`
> - DTO: `[DtoName]`
> - Service: `[ServiceMethod]`
> - Columns: [count]
> - Row actions: [list]
> - Features: [list enabled features]
>
> Ready to generate? (Yes/No)

**→ Wait for answer. If "Yes" and any action opens a new dialog, generate those dialogs first (via Q2A flow), then the grid.**

---

## PATH 2D: Other Component Type

After Q1 answer = "Other":

- If the workspace contains multiple apps/projects, first ask which app/project the component belongs to.

### Q2D-1: Component Description
> **Briefly describe the component you need:**
>
> Example:
> - "A card component that displays summary statistics (count, progress, etc.)"
> - "A notification banner component"
> - "A mini chart/graph widget"

**→ Wait for answer.**

### Q2D-2: Reference Search
> I'll search the repo for similar existing components to use as a reference pattern.
>
> *[After search] Found these reference components:*
> - [Reference 1] — [brief description]
> - [Reference 2] — [brief description]
>
> **Should I adapt the structure from [Reference 1]?** (Yes/No)

**→ Wait for answer. If "Yes", use that pattern. If "No", ask Q2D-3.**

### Q2D-3: Alternative Reference
> **Which reference component should I use as a template?**
> - [Reference 2]
> - [Reference 3]
> - Other (describe)

**→ Wait for answer. Then proceed to component-specific questions based on the reference type (e.g., if it's a form-like component, ask Q2B questions).**

---

## KEY PRINCIPLES (apply to all paths)

1. **Batch only truly independent questions; otherwise ask one at a time** — Use a single question-tool call for questions whose options don't depend on each other's answers (as called out per-path above). For any question whose options or wording depend on a prior answer, ask it separately and always wait for the user's answer before asking the dependent question.
2. **Type Safety** — Use nameof(ActualComponentParameter) when referring to component-parameter names in keys or callbacks, replacing ActualComponentParameter with the real component property name (e.g., nameof(Id) for a parameter named Id); declare method parameters normally.
3. **Localization** — Follow the project's discovered localization convention for all user-facing text. Only add new keys when this skill introduces new user-facing text, and when it does, add the key — with a real, appropriate translation — to every locale resource file the project already maintains.
4. **Callbacks** — When constructing callbacks programmatically, use `EventCallback.Factory.Create(this, callback)` (or the generic overload with a receiver and callback); in Razor markup, bind the handler directly.
5. **Consistency** — Follow the established pattern discovered for the chosen component type; never invent a new pattern if a working one already exists
6. **Validation** — Include validation in forms using whichever validator the project already uses (e.g. `DataAnnotationsValidator` or `FluentValidationValidator`), derived from DTO data annotations
7. **Error Handling** — Wrap service calls in try/catch and surface errors using the project's existing error-display convention
8. **Loading States** — Use the project's existing loading-indicator mechanism, if one exists
9. **Naming** — PascalCase for component parameters, camelCase for method parameters
10. **Never copy exact names** — Only imitate structure from reference components found in the Discovery Phase; adapt names, routes, and types to the new component's purpose

---

## Execution Summary

1. Run the Discovery Phase to learn the project's component library, dialog/form/grid conventions, localization approach, and folder/naming conventions.
2. Ask Q1 (component type).
3. Based on the answer, ask only the relevant path questions (2A/2B/2C/2D), batching only where explicitly called out and otherwise one at a time, always waiting for dependent answers before proceeding.
4. Inspect reference files discovered in-repo as needed to match structure precisely.
5. Chain paths if needed (e.g., Dialog → Form, Grid → Dialog → Form).
6. Generate and deliver the code, following the discovered conventions exactly.
