# Building the dashboard in Power BI Desktop

Step-by-step instructions for building a 2-page Power BI report from the CSVs in `dashboard/data/`.
No Power BI experience is assumed. Plan on about 1–2 hours the first time.

- **Page 1, "Overview":** cohort flow, overall AUROC with 95% CIs for both models, and the models compared with APACHE IVa.
- **Page 2, "Subgroups":** AUROC with 95% CI for each subgroup, sorted, with a reference line at 0.5. It has slicers for mortality definition and model, and groups with too few events are greyed out.

Power BI Desktop changes its menus from time to time. If a label below doesn't quite match what you
see, look for the closest equivalent in the same pane.

---

## 0. Before you start

1. Install **Power BI Desktop** (free) from the Microsoft Store. It runs on Windows only.
2. Make sure the CSVs are up to date. From the repo root:
   ```
   python dashboard/export_csvs.py
   ```
   This should print 5 file names with row counts. It only reshapes `reports/tables/*.csv` and
   `reports/cohort_flow.md`. It doesn't compute anything new.
3. Open Power BI Desktop → **Blank report**.
4. **Set the import locale first.** This stops numbers like `0.7044` being read as `7044` on PCs
   set to a comma-decimal region.
   **File → Options and settings → Options → (under CURRENT FILE) Regional settings → Locale for
   import → English (United States) → OK.**
5. **File → Save as** → save it as `dashboard/icu_audit.pbix`.

### Words used below

| Term | Where it is |
| --- | --- |
| **Data pane** | Right-hand side, lists your tables and their columns. |
| **Visualizations pane** | Just left of the Data pane. It has three icons at the top: **Build visual** (chart icon), **Format visual** (paintbrush), **Analytics** (magnifying glass). Analytics only appears for some chart types. |
| **Well** | A drop box in *Build visual* such as **Y-axis**, **X-axis**, **Tooltips**. You drag columns or measures from the Data pane into them. |
| **Measure** | A small DAX formula that Power BI calculates for whatever is on screen. Shown with a calculator icon in the Data pane. |

---

## 1. Load the five CSVs

Repeat for each file in `dashboard/data/`:

1. **Home → Get data → Text/CSV**.
2. Pick the file → **Open**.
3. A preview window appears. Check that **Delimiter** says *Comma* and the numbers look right
   (e.g. `0.7044`, not `7044`). Click **Load**.

Files to load:

| File | Table name in Power BI |
| --- | --- |
| `cohort_flow.csv` | cohort_flow |
| `overall_auroc.csv` | overall_auroc |
| `apache_auroc.csv` | apache_auroc |
| `apache_paired_diff.csv` | apache_paired_diff |
| `subgroup_auroc.csv` | subgroup_auroc |

### 1a. Check the column types

Click the **Table view** icon (the grid, on the far left). Select each table on the right and
check these columns. To change a type, click the column header, then **Column tools → Data type**.

| Table | Column | Type should be |
| --- | --- | --- |
| subgroup_auroc | `group` | **Text** (it contains hospital IDs as well as names like "Female") |
| subgroup_auroc | `too_few_events` | **True/False** |
| all tables | `auroc`, `auroc_lo`, `auroc_hi`, `auroc_diff*`, `auroc_model`, `auroc_apache` | **Decimal number** |
| all tables | `n`, `events`, `step`, `stays`, `stays_removed`, `hospital_ids` | **Whole number** |

In `subgroup_auroc`, some `auroc` cells are empty. That's expected: a hospital ID with no deaths
has no defined AUROC. Leave them blank and **don't** replace them with 0.

### 1b. Remove auto-created relationships

The tables are independent and should **not** be linked to each other.

1. Click the **Model view** icon (three connected boxes, far left).
2. If you see any lines joining tables, right-click each line → **Delete** → **OK**.
3. To stop it happening again: **File → Options and settings → Options → (CURRENT FILE) Data Load
   → untick "Autodetect new relationships after data is loaded" → OK.**

---

## 2. Create the DAX measures

To add a measure: in the Data pane, **right-click the table named in the heading → New measure**.
A formula bar opens at the top. Delete what's there, paste the formula, and press **Enter**.
The measure appears under that table with a calculator icon.

Then set the number format. With the measure selected, go to **Measure tools → Format →
Decimal number** and set decimal places to **3**. Bar colour measures are the exception (they are text).

Each `MAX(...)` below picks the single value for the bar being drawn. Every bar on these charts is
exactly one row of the CSV, so `MAX` just returns that row's value.

### On table `cohort_flow`

```DAX
Final cohort stays =
VAR last_step = MAX ( cohort_flow[step] )
RETURN
    CALCULATE ( SUM ( cohort_flow[stays] ), cohort_flow[step] = last_step )
```

```DAX
Distinct hospital IDs =
VAR last_step = MAX ( cohort_flow[step] )
RETURN
    CALCULATE ( SUM ( cohort_flow[hospital_ids] ), cohort_flow[step] = last_step )
```

Use **Whole number** format for these two, not 3 decimals.

The new **Card** visual has no display-units setting for its callout value, so it would show
`1213` as "1K". These two text measures format the numbers in full for the cards:

```DAX
Final cohort stays (display) = FORMAT ( [Final cohort stays], "#,0" )
```

```DAX
Distinct hospital IDs (display) = FORMAT ( [Distinct hospital IDs], "#,0" )
```

They return text, so leave their format as it is.

### On table `overall_auroc`

```DAX
Overall AUROC = MAX ( overall_auroc[auroc] )
```

```DAX
Overall AUROC lower = MAX ( overall_auroc[auroc_lo] )
```

```DAX
Overall AUROC upper = MAX ( overall_auroc[auroc_hi] )
```

### On table `apache_auroc`

```DAX
APACHE subset AUROC = MAX ( apache_auroc[auroc] )
```

```DAX
APACHE subset AUROC lower = MAX ( apache_auroc[auroc_lo] )
```

```DAX
APACHE subset AUROC upper = MAX ( apache_auroc[auroc_hi] )
```

```DAX
APACHE bar colour =
IF (
    SELECTEDVALUE ( apache_auroc[model] ) = "APACHE IVa",
    "#5A5A5A",    -- dark grey: the APACHE IVa reference score
    "#2F6DB5"     -- blue: our models
)
```

### On table `apache_paired_diff`

```DAX
AUROC diff vs APACHE = MAX ( apache_paired_diff[auroc_diff] )
```

```DAX
AUROC diff lower = MAX ( apache_paired_diff[auroc_diff_lo] )
```

```DAX
AUROC diff upper = MAX ( apache_paired_diff[auroc_diff_hi] )
```

### On table `subgroup_auroc`

These return blank unless exactly one mortality definition and one model are selected. That
stops Power BI from quietly adding the two models' AUROCs together if a slicer is left on
"select all".

```DAX
Subgroup AUROC =
IF (
    HASONEVALUE ( subgroup_auroc[label] ) && HASONEVALUE ( subgroup_auroc[model] ),
    MAX ( subgroup_auroc[auroc] )
)
```

```DAX
Subgroup AUROC lower =
IF (
    HASONEVALUE ( subgroup_auroc[label] ) && HASONEVALUE ( subgroup_auroc[model] ),
    MAX ( subgroup_auroc[auroc_lo] )
)
```

```DAX
Subgroup AUROC upper =
IF (
    HASONEVALUE ( subgroup_auroc[label] ) && HASONEVALUE ( subgroup_auroc[model] ),
    MAX ( subgroup_auroc[auroc_hi] )
)
```

```DAX
Subgroup bar colour =
IF (
    SELECTEDVALUE ( subgroup_auroc[too_few_events] ) = TRUE (),
    "#C8C8C8",    -- light grey: fewer than 20 deaths, not interpretable
    "#2F6DB5"     -- blue: enough deaths for a CI
)
```

```DAX
Subgroup chart title =
"AUROC by " & SELECTEDVALUE ( subgroup_auroc[grouping], "(pick a grouping)" )
    & "  ·  " & SELECTEDVALUE ( subgroup_auroc[label], "(pick a definition)" )
    & "  ·  " & SELECTEDVALUE ( subgroup_auroc[model], "(pick a model)" )
```

You should now have **19 measures**: 4 + 3 + 4 + 3 + 5.

---

## 3. Page 1: "Overview"

Rename the page: double-click the **Page 1** tab at the bottom → type `Overview` → Enter.

**Set the canvas size first.** New pages can default to a larger size. Click an empty part of
the canvas → **Format page → Canvas settings → Type**: *Custom*, Width `1280`, Height `720`.
Do this on every page.

Suggested layout on the 1280 × 720 canvas:

```
┌──────────────────────────────────────────────────────────────┐
│ Title text box                                               │
├──────────────┬───────────────────────────────────────────────┤
│ Card  │ Card │  (B) Overall AUROC with 95% CI                │
├──────────────┤                                               │
│ (A) Cohort   ├───────────────────────┬───────────────────────┤
│     flow     │ (C) AUROC on stays    │ (D) Model minus       │
│   funnel     │     with APACHE IVa   │     APACHE IVa        │
└──────────────┴───────────────────────┴───────────────────────┘
```

To set an exact size and position for any visual: select it → **Format visual → General →
Properties → Size / Position**.

### 3.1 Title

1. **Insert → Text box**. Type: `ICU mortality model audit: overview`. Set it to 20 pt bold.
2. On a second line, in 11 pt, type:
   `eICU-CRD demo · pooled out-of-fold predictions (GroupKFold by hospital ID) · 95% bootstrap CIs`

### 3.2 Two cards (final cohort size)

1. Click an empty part of the canvas. In **Visualizations → Build visual**, click the **Card** icon.
2. Drag the measure **Final cohort stays (display)** into **Fields**.
3. **Format visual → Visual → Category label**: On. Then **General → Title**: Off.
   In the Fields well, double-click the field name and rename it `ICU stays in final cohort`.
4. Repeat with **Distinct hospital IDs (display)**, renaming it `distinct hospital IDs`.
   (Use that wording, not "hospitals". The data only identifies hospital IDs.)

### 3.3 (A) Cohort flow funnel

1. Click empty canvas → click the **Funnel** icon.
2. Drag `cohort_flow[rule]` → **Category**.
3. Drag `cohort_flow[stays]` → **Values**. It shows as "Sum of stays". That's fine because each
   rule is one row.
4. Drag `cohort_flow[stays_removed]` and `cohort_flow[reason]` → **Tooltips**. For `reason`,
   click the little arrow next to it in the well and choose **First** so it shows the text.
5. Funnels sort by value from largest to smallest. Stays only ever go down at each step, so this
   is also step order (0 at top, 6 at bottom). To check, hover each bar and compare with
   `reports/cohort_flow.md`.
6. **Format visual → Visual → Data labels**: On.
   **General → Title → Text**: `Cohort flow (ICU stays remaining after each rule)`.

7. **Stop the funnel filtering the cards.** Clicking a funnel bar would otherwise filter the
   cards (and the other charts). Select the funnel → **Format → Edit interactions**. Each other
   visual on the page now shows small icons above it: click the **None** icon (circle with a line
   through it) on both cards. Do the same on the charts if you don't want them filtered either.
   Click **Edit interactions** again to finish.

*Prefer a bar chart?* Use **Clustered bar chart** instead, with Y-axis = `rule`, X-axis = `stays`.
Then go to **More options (…) on the visual → Sort axis → stays → Sort descending**.

### 3.4 (B) Overall AUROC with 95% CI

1. Click empty canvas → **Clustered bar chart** icon (horizontal bars).
2. **Y-axis**: `overall_auroc[bar_label]`.
3. **X-axis**: measure **Overall AUROC**.
4. **Tooltips**: `overall_auroc[n]`, `overall_auroc[events]`, **Overall AUROC lower**,
   **Overall AUROC upper**.
5. Sort: **More options (…) → Sort axis → bar_label**, then **… → Sort axis → Sort ascending**.
   This groups the A (in-hospital) rows together, then the B (ICU) rows.
6. Add error bars (see [How to add error bars](#how-to-add-error-bars) below) using
   **Overall AUROC lower** / **Overall AUROC upper**.
7. Add a reference line at 0.5 (see [How to add a reference line](#how-to-add-a-reference-line)).
8. **Format visual → Visual → X-axis → Range**: Minimum `0`, Maximum `1`.
9. **Data labels**: On, so each bar shows its AUROC.
10. Title: `Overall AUROC (95% CI), all 1213 stays`. Check that 1213 matches `n` in the tooltip.
    If you re-run the pipeline and `n` changes, update the title.

### 3.5 (C) AUROC on the stays that have an APACHE IVa score

APACHE IVa isn't available for every stay, so this comparison uses a smaller set of stays
(`n` in `apache_auroc.csv`). Don't compare these bars with chart (B), which uses all stays.

1. **Clustered bar chart**. **Y-axis**: `apache_auroc[bar_label]`. **X-axis**: **APACHE subset AUROC**.
2. Tooltips: `apache_auroc[n]`, `apache_auroc[events]`.
3. Sort by `bar_label` ascending, as in 3.4 step 5.
4. Error bars: **APACHE subset AUROC lower** / **APACHE subset AUROC upper**.
5. Colour APACHE differently: **Format visual → Visual → Bars → Colors → the *fx* button** next to
   the colour. Set **Format style** to *Field value* and **What field should we base this on?**
   to the measure **APACHE bar colour**. Click **OK**.
6. X-axis range 0 to 1, reference line at 0.5, data labels on.
7. Title: `AUROC on stays with an APACHE IVa score`.

### 3.6 (D) Model minus APACHE IVa (paired difference)

This is the correct way to compare a model with APACHE. Both were scored on the *same* stays, so
the difference has its own CI. Checking whether the two separate CIs in chart (C) overlap is not
a valid test.

1. **Clustered bar chart**. **Y-axis**: `apache_paired_diff[bar_label]`.
   **X-axis**: **AUROC diff vs APACHE**.
2. Tooltips: `apache_paired_diff[auroc_model]`, `apache_paired_diff[auroc_apache]`,
   `apache_paired_diff[n]`.
3. Sort by `bar_label` ascending.
4. Error bars: **AUROC diff lower** / **AUROC diff upper**.
5. Reference line at **0** (not 0.5). If the error bar doesn't cross 0, the difference is
   distinguishable from zero.
6. Leave the X-axis range on Auto. The values can be negative.
7. Title: `AUROC difference: model minus APACHE IVa (paired 95% CI)`.

---

## 4. Page 2: "Subgroups"

Add a page: click **+** next to the page tabs at the bottom. Rename it `Subgroups`.
Set its canvas to 1280 × 720 as in section 3: **Format page → Canvas settings**.

Layout:

```
┌──────────────────────────────────────────────────────────────┐
│ Title text box                                               │
├──────────────┬───────────────────────────────────────────────┤
│ Slicer:      │                                               │
│  Grouping    │   AUROC by subgroup (bar chart, sorted,       │
│ Slicer:      │   error bars, line at 0.5, grey = too few     │
│  Mortality   │   events)                                     │
│  definition  │                                               │
│ Slicer:      │                                               │
│  Model       │                                               │
│ Grey-bar key │                                               │
└──────────────┴───────────────────────────────────────────────┘
```

### 4.1 Title

**Insert → Text box**: `Subgroup AUROC (95% CI)`, 20 pt bold.

### 4.2 Three slicers

For each of the three rows below:

1. Click empty canvas → **Slicer** icon.
2. Drag the column into **Field**.
3. **Format visual → Visual → Slicer settings → Options → Style**: *Dropdown*.
4. **Slicer settings → Selection → Single select**: On. This matters because the measures
   show nothing unless exactly one value is chosen.
5. **Slicer header → Title text**: as listed.
6. Pick a starting value in the slicer.

| Slicer | Field | Header text | Start with |
| --- | --- | --- | --- |
| 1 | `subgroup_auroc[grouping]` | Grouping | Age band |
| 2 | `subgroup_auroc[label]` | Mortality definition | A: in-hospital mortality |
| 3 | `subgroup_auroc[model]` | Model | Gradient boosting |

The grouping slicer isn't strictly part of the brief. Without it, though, every subgroup (and all
186 hospital IDs) would land on one axis.

### 4.3 The subgroup bar chart

1. Click empty canvas → **Clustered bar chart**. Make it fill the right-hand side.
2. **Y-axis**: `subgroup_auroc[group]`.
3. **X-axis**: measure **Subgroup AUROC**.
4. **Tooltips**: `subgroup_auroc[n]`, `subgroup_auroc[events]`, `subgroup_auroc[too_few_events]`,
   **Subgroup AUROC lower**, **Subgroup AUROC upper**.
   - For `n` and `events`, the well shows "Sum of n". That's fine: each bar is one row.
   - For `too_few_events`, click its arrow → **First**.
5. **Sort:** **More options (…) → Sort axis → Subgroup AUROC**, then **… → Sort axis →
   Sort descending**. The highest AUROC is now at the top.
6. **Error bars**: **Subgroup AUROC lower** / **Subgroup AUROC upper** (see below).
   Grey groups have no CI in the data, so they correctly get no error bar.
7. **Reference line at 0.5** (see below). Label it `0.5 = no better than chance`.
8. **X-axis range**: Minimum `0`, Maximum `1`.
9. **Grey out groups with too few events:**
   **Format visual → Visual → Bars → Colors → *fx***. Set **Format style** to *Field value* and
   **What field should we base this on?** to **Subgroup bar colour**. Click **OK**.
   (The *fx* button only appears when the **Legend** well is empty. Keep it empty.)
10. **Data labels**: On, 3 decimals.
11. **Dynamic title:** **Format visual → General → Title → Text → *fx***. Set **Format style** to
    *Field value* and the field to **Subgroup chart title** → **OK**.

### 4.4 Key for the grey bars

The colours come from a measure, so Power BI won't draw a legend for them. Add one by hand:
**Insert → Text box** under the slicers:

> **Grey bar** = fewer than 20 deaths in that group. The AUROC is shown for completeness only.
> There's no CI and it should not be interpreted.
> A group missing from the chart has no deaths (or no survivors), so AUROC is undefined.

### 4.5 Things you'll notice (expected, not bugs)

- **Hospital ID**: every hospital ID has fewer than 20 deaths, so every bar is grey. Most have no
  AUROC at all. This is the point made in `reports/per_hospital.md`: per-hospital AUROC can't be
  evaluated in the demo data.
- **B: ICU mortality** has fewer deaths than A, so more groups turn grey.
- When you change slicers, the sort order stays on "Subgroup AUROC, descending".

---

## How to add error bars

Error bars use the **Analytics** pane. The bounds are absolute values (the CI ends themselves),
not distances from the bar.

1. Select the bar chart.
2. **Visualizations → Analytics** (magnifying-glass icon) → expand **Error bars**.
3. Toggle **Error bars** On.
4. Under **Options**:
   - **Series** / **Measure**: the bar's measure (e.g. *Subgroup AUROC*). It's usually pre-selected.
   - **Upper bound**: drag the *… upper* measure from the Data pane into this box.
   - **Lower bound**: drag the *… lower* measure into this box.
   - **Relationship to measure**: **Absolute**. This is important. *Relative* would treat the
     bounds as distances from the bar and draw the wrong interval.
5. Under **Bar** (or **Error bar**) styling: colour dark grey `#333333`, width 2 px.
   Turn **Markers** off if shown.
6. Check one bar by hovering it: the error bar's ends should match the lower/upper values in the
   tooltip.

**If you copied an existing chart** to start a new one, the error bars keep pointing at the old
chart's measures. After swapping in the new X-axis measure, go back to **Analytics → Error bars →
Options** and re-point **Series**, **Upper bound** and **Lower bound** to the new measures.

## How to add a reference line

1. Select the bar chart → **Analytics** pane.
2. Expand **X-Axis Constant Line** (in a horizontal bar chart, values are on the X-axis) →
   **+ Add line**.
3. **Value**: `0.5` (or `0` for chart D).
4. **Line**: colour `#B00020`, style *Dashed*, width 1.
5. **Data label**: On. **Text**: *Name*. Rename the line (pencil icon next to "Line 1") to
   `0.5 = chance` (or `0 = no difference`).

---

## 5. Finish

1. **View → Themes**: pick a plain theme, e.g. *Default*. The colours that matter are set by the
   measures above.
2. Check each page with every slicer combination. Bars should never disappear when a single
   value is chosen in all three slicers, except groups with undefined AUROC.
3. **File → Save**.

### Updating after re-running the pipeline

```
python run_all.py
python dashboard/export_csvs.py
```

Then in Power BI: **Home → Refresh**. Also update any numbers you typed into titles (e.g. "1213
stays").

### Troubleshooting

| Problem | Fix |
| --- | --- |
| AUROC shows as 7044 or 0 | Locale problem. Do step 0.4, then **Home → Transform data**, select the table, **Applied steps → Changed Type**, delete it, and set the types again with locale English (US): right-click the column header → **Change type → Using locale…**. |
| Subgroup chart is empty | A slicer has nothing or several values selected. Pick exactly one value in each. |
| No *fx* button for bar colour | Something is in the **Legend** well. Remove it. |
| Error bars draw from 0 or look too long | **Relationship to measure** is not *Absolute*. |
| A slicer on page 2 changes charts on page 1 | A relationship was auto-created. Delete it (step 1b). |
| `group` column shows numbers summed | Set its type to **Text** (step 1a). |
