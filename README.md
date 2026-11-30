# InternMatch – Internship Recommendation Portal

InternMatch is a small website made with Python and Flask.
Students add their skills, and the website shows how well they match each internship.
An admin can manage internships and students.

---

## 1. What you need first

| Need | How to check |
|------|--------------|
| Python 3.9 or newer | Open a terminal and type `python --version` |
| Internet (first time only) | To install Flask and to load the page styles |
| A web browser | Chrome, Edge, Firefox, etc. |

**Python not installed?**
Download it from https://www.python.org/downloads/
On Windows, tick **"Add Python to PATH"** on the first screen of the installer.

---

## 2. First-time setup (do these steps one by one)

### Step 1: Get the project folder
Unzip `internmatch.zip`. You will get a folder named `internmatch`.
It should contain `app.py`, `requirements.txt`, and the `templates` and `static` folders.

### Step 2: Open a terminal inside that folder

**Windows**
- Open the `internmatch` folder in File Explorer.
- Click the address bar, type `cmd` and press Enter.

**Windows with VS Code, macOS or Linux**
- Open the `internmatch` folder in VS Code and choose **Terminal > New Terminal**.
- Or open a terminal and type: `cd path/to/internmatch`

### Step 3: Create a virtual environment
This keeps the project's packages separate from the rest of your computer.

**Windows**
```bash
py -m venv venv
```

**macOS / Linux**
```bash
python3 -m venv venv
```

### Step 4: Turn the virtual environment on

**Windows (Command Prompt)**
```bash
venv\Scripts\activate
```

**Windows (PowerShell)**
```bash
venv\Scripts\Activate.ps1
```

**macOS / Linux**
```bash
source venv/bin/activate
```

You will now see `(venv)` at the start of the terminal line. That means it worked.

### Step 5: Install Flask
```bash
pip install -r requirements.txt
```

### Step 6: Start the website
```bash
python app.py
```
The first time, the app creates its database file `internmatch.db` by itself and adds sample internships.

### Step 7: Open the website
Open your browser and go to:

**http://127.0.0.1:5000**

Done. The website is running.

---

## 3. First use of the website

### As a student
1. Click **Create profile** and register.
2. Log in on the **Student** tab.
3. Open **My profile**, tap some skill suggestions and click **Save profile**.
4. Open the **Dashboard** to see your match scores.

### As the admin
The admin account is created automatically the first time the app starts. You do not register it.
1. Open the login page and choose the **Admin** tab.
2. Log in with:
   - Email: `admin@internmatch.demo`
   - Password: `admin123`
3. You will see the Admin console with a dark sidebar.

To use a different admin password, set the `ADMIN_PASSWORD` environment variable before starting the app
(Windows: `set ADMIN_PASSWORD=MyNewPass` then `python app.py`; macOS / Linux: `ADMIN_PASSWORD=MyNewPass python app.py`).
The admin password is reset to that value every time the app starts with it set.

Admin accounts only work on the Admin tab. Student accounts only work on the Student tab.

---

## 4. Stop and start again

**To stop the website:** click the terminal and press `Ctrl + C`.

**Next time you want to run it** (no need to install again):
1. Open a terminal in the `internmatch` folder.
2. Turn on the virtual environment (Step 4).
3. Run `python app.py`
4. Open http://127.0.0.1:5000

---

## 5. If something goes wrong

| Problem | Fix |
|---------|-----|
| `python` is not recognized | Try `py` (Windows) or `python3` (macOS / Linux). If that fails, install Python again and tick "Add Python to PATH". |
| `pip` is not recognized | Use `python -m pip install -r requirements.txt` |
| PowerShell says "running scripts is disabled" | Use Command Prompt (`cmd`) instead, or run `Set-ExecutionPolicy -Scope Process Bypass` and try Step 4 again. |
| `No module named flask` | The virtual environment is not on. Do Step 4, then Step 5 again. |
| "Address already in use" / port 5000 is busy | Open `app.py`, go to the last line and change it to `app.run(debug=True, port=5001)`. Then open http://127.0.0.1:5001 |
| Page looks plain, with no colours | The page styles load from the internet. Connect to the internet and refresh. |
| Forgot the admin password | Start the app once with `ADMIN_PASSWORD` set to a new password (see section 3). No data is lost. Without it, the password is `admin123`. |
| Want to start with a clean database | Stop the website, delete `internmatch.db`, run `python app.py` again. |

---

## 6. Features

**Students**
- Register, log in (with show/hide password), change password
- Profile with tap-to-add skill suggestions
- **Weighted match score** with a label (Excellent, Good, Fair, Low) and a "Why this score?" breakdown on every card
- Missing skills with a beginner lesson link and an **"I know this"** button that adds the skill to your profile
- **Application tracker**: Applied, Interview, Offer, Rejected, with private notes
- **Notifications** (bell icon): deadline reminders for saved roles and new internships that match you well
- Dashboard with top-5 matches, skills worth learning, your application pipeline and a "closing soon" list
- Search, filters (domain, location, level, minimum match %), sorting and pages
- Save and remove internships, Apply button
- **Colour themes** (Ocean, Violet, Sunset, Forest) with the 🎨 button, plus light and dark mode
- Mobile tab bar

**Admin**
- Separate teal console with a dark sidebar
- Overview with counts, applications tracked, most popular internships and a "needs attention" list
- **Candidates page** for every internship: students ranked by match, missing skills, who saved or applied, with CSV download
- Add, edit, delete, reopen and clean up internships, now with **preferred skills** and **accepted qualifications**
- **Accuracy test** page: runs the scoring on 35 hand-labelled demo pairs and shows accuracy, precision, recall and F1 at any threshold
- Student list with search, filters and a full student page
- Reset a student's password or delete a student
- Skill insights (most wanted skills, skill gaps)
- Download students, internships and candidates as CSV

---

## 7. How the match score works

The score is a weighted mix of up to five parts:

| Part | Weight | How it is scored |
|------|--------|------------------|
| Required skills | 50% | matched required skills / total required skills |
| Preferred skills | 15% | matched nice-to-have skills / total nice-to-have skills |
| Interests | 15% | 100 if an interest fits the internship's domain or title, 50 for a partial word match |
| Location | 10% | 100 if the internship is Remote or in your preferred place |
| Qualification | 10% | 100 if your qualification is one the internship accepts |

A part is skipped when it does not apply (for example the internship lists no preferred skills, or the student left
the location empty). The remaining weights are re-scaled to 100%, so a student who only added skills is scored on skills.

Labels: 80%+ Excellent, 60%+ Good, 40%+ Fair, below 40% Low.

Example: an internship needs Python, SQL and Git, and you know Python and SQL. Required skills = 67%.
If your interest also fits the domain (100%) and the location fits (100%), the weighted score is higher than 67%.

---

## 8. Project structure

```
internmatch/
├── app.py              all pages and logic
├── requirements.txt    the packages to install (Flask)
├── internmatch.db      database (made automatically on first run)
├── static/
│   └── style.css       colours and layout
└── templates/          HTML pages
    ├── base.html           student layout
    ├── tracker.html        application tracker
    ├── notifications.html  deadline reminders and new matches
    ├── admin_evaluation.html  accuracy test
    ├── admin_candidates.html  ranked students for one internship
    ├── admin_base.html     admin layout
    └── ...                 one file for each page
```

---

## 9. Suggested demonstration
1. Register a student and add skills on the profile page.
2. Show the Dashboard, then the Internships page with filters.
3. Save one internship and remove it. Switch to dark mode.
4. Log out. Log in on the **Admin** tab.
5. Show Overview, Insights and a student's page. Add an internship with a deadline.
6. Try the admin email on the **Student** tab to show it is rejected.

---

## 10. Notes
- The internships are sample data, not real vacancies. Replace them and add real apply links before real use.
- Change `app.secret_key` in `app.py` before putting the site online.
- The admin account is chosen by one fixed email. This is fine for a classroom demo but is **not** safe for a real website.
- Do not copy the `venv` folder to another computer. Each computer makes its own (Step 3).
