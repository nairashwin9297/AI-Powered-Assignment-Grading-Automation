# Grade Pilot — AI-Powered Grading Pipeline

An AI-powered grading tool for TAs and professors. Upload student Jupyter notebooks, let Claude evaluate them against your rubric, review and adjust the feedback, then copy grades and comments into Canvas.

## Setup

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Run the app
streamlit run app.py
```

You'll need an **Anthropic API key** — enter it in the sidebar when the app launches.

## How It Works

### Step 1: Assignment Setup
- Paste the assignment rubric/requirements
- Define each question with its point value
- Optionally paste a reference solution (improves grading accuracy)
- Save the config so you can reuse it

### Step 2: Upload & Parse
- Upload all student `.ipynb` files at once
- The parser extracts code cells, markdown cells, and text outputs
- Preview what each notebook looks like before grading

### Step 3: Grade
- Hit "Start Grading" and Claude evaluates each notebook
- Progress bar shows how far along the batch is
- Results summary table shows scores at a glance

### Step 4: Review & Finalize
- Step through students one by one (prev/next navigation)
- Left side: student's code. Right side: Claude's feedback
- Edit scores and feedback per question directly
- Canvas comment auto-regenerates as you edit — copy it straight into Canvas
- Approve or flag each student for professor review
- Export all grades as JSON when done

## Project Structure

```
grading_pipeline/
├── app.py              # Main Streamlit app (all pages)
├── parser.py           # .ipynb parsing and formatting
├── grader.py           # Claude API calls and prompt construction
├── requirements.txt    # Python dependencies
├── data/               # Auto-created: stores configs and exports
└── README.md
```

## Tips

- **Reference solutions matter.** Claude grades much more accurately when it knows what the correct answer looks like.
- **Be specific in your rubric.** "Code should be clean" is vague. "Functions should have docstrings and variable names should be descriptive" gives Claude something concrete to check.
- **Use Sonnet for quality, Haiku for speed.** Sonnet is the default and recommended. Haiku works for simpler assignments where you just need a quick first pass.
- **Review is the critical step.** Claude will occasionally misjudge things — partial credit edge cases, creative solutions it doesn't recognize. Your review catches these.

## Cost Estimate

Rough numbers per assignment cycle (assuming ~50 students, ~500 lines per notebook):
- **Sonnet**: ~$2-5 total for a full class
- **Haiku**: ~$0.50-1 total for a full class
