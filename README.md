# 🎓 ExamSync – Smart Examination Management System

### Making Examination Planning Easier and Smarter

## 📌 About the Project

ExamSync is a web-based examination management system designed to make exam planning easier for colleges.

Managing examinations manually can be difficult. Colleges have to prepare timetables, assign rooms, arrange seating, manage faculty duties, and avoid clashes.

ExamSync helps automate these tasks and brings everything together in one place.

## ✨ Main Features

- **Automatic Timetable:** Creates an exam timetable while avoiding student exam clashes.
- **Room Allocation:** Assigns suitable rooms for examinations.
- **Seating Arrangement:** Creates seating plans for students.
- **Faculty Duties:** Assigns faculty members and teaching assistants to exam rooms.
- **Schedule Checking:** Checks the generated schedule using 13 validation checks.
- **PULSE:** Helps handle unexpected problems, such as an unavailable invigilator.
- **Dashboard:** Shows useful examination information and analytics.
- **AI Assistant:** Helps users find answers from available project information.
- **Different User Roles:** Provides different views for administrators, faculty members, and students.

## ⚙️ How Does ExamSync Work?

The system follows a step-by-step process:

1. **Collect Data:** Reads examination information from CSV files.
2. **Check Data:** Checks whether the required information is available.
3. **Save Data:** Stores the information in the database.
4. **Create Timetable:** Finds suitable dates and time slots for examinations.
5. **Assign Rooms:** Selects rooms according to examination requirements.
6. **Arrange Seats:** Assigns students seats while following seating rules.
7. **Assign Staff:** Distributes faculty members and teaching assistants.
8. **Validate Schedule:** Checks whether the final schedule follows the required rules.
9. **Publish Schedule:** Makes the schedule available after successful validation.

## 🧠 How Does the Scheduling System Work?

ExamSync uses different methods to prepare the examination schedule.

- **Greedy Search:** Helps find a suitable timetable by selecting available options step by step.
- **Local Search:** Improves the timetable by trying better arrangements.
- **Clash Graph:** Helps identify possible conflicts between examinations.
- **Maximum Flow:** Helps assign faculty members and other staff according to their required duties.
- **BM25 Search:** Helps the AI assistant find relevant information from available documents.

**Note:** This project does not train a machine learning model. It uses scheduling algorithms and search techniques to solve examination planning problems.

## 🛠️ Technologies Used

| Technology | Purpose |
|---|---|
| Python | Main programming language |
| Flask | Runs the web application |
| PostgreSQL | Stores project data |
| SQLite | Provides a local database option |
| Psycopg | Connects Python with PostgreSQL |
| HTML | Creates the webpage structure |
| CSS | Handles webpage styling |
| JavaScript | Makes the website interactive |
| Bootstrap | Helps design the user interface |
| PyPDF | Reads PDF documents |
| Pytest | Runs project tests |

## 📁 Project Structure

```text
ExamSync/
│
├── ai/
│   ├── __init__.py
│   └── assistant.py
│
├── app/
│   ├── __init__.py
│   ├── web.py
│   ├── seed.py
│   ├── routes.py
│   ├── data.py
│   ├── pg.py
│   ├── insights.py
│   └── db.py
│
├── solver/
│   ├── __init__.py
│   ├── common.py
│   ├── recovery.py
│   ├── engine.py
│   └── validator.py
│
├── data/
│   └── dataset/
│       ├── students.csv
│       ├── subjects.csv
│       ├── departments.csv
│       ├── rooms.csv
│       ├── seats.csv
│       ├── slots.csv
│       ├── exam_days.csv
│       ├── registrations.csv
│       ├── personnel.csv
│       ├── personnel_availability.csv
│       ├── personnel_unavailability.csv
│       ├── room_availability.csv
│       ├── cohorts.csv
│       ├── policy.csv
│       └── README.txt
│
├── static/
│   ├── index.html
│   ├── css/
│   │   └── style.css
│   ├── js/
│   │   ├── core.js
│   │   ├── views.js
│   │   └── extra.js
│   └── vendor/
│       └── bootstrap.min.css
│
├── tests/
│   └── test_examsync.py
│
├── run.py
├── requirements.txt
├── .env.example
├── README.md
├── POSTGRES.md
├── DECISIONS.md
└── .gitignore
```

## 📊 Dataset Information

The project uses a sample dataset containing:

- 600 students
- 161 courses
- 3,016 course registrations
- Departments, rooms, seats, examination slots, and staff information

The dataset is synthetic, meaning it is created for testing and demonstration purposes.

It does not contain elective subjects or backlog examinations.

## 🚀 How to Run the Project

### 1. Download the Project

Clone the repository:

```bash
git clone YOUR_REPOSITORY_LINK
```

Move into the project folder:

```bash
cd ExamSync
```

### 2. Create a Virtual Environment

```bash
python -m venv venv
```

Activate it on Windows:

```bash
venv\Scripts\activate
```

### 3. Install Required Libraries

```bash
pip install -r requirements.txt
```

### 4. Set Up Environment Variables

Copy `.env.example` and create a file named `.env` in the project folder.

Example:

```env
DATABASE_URL=
SECRET_KEY=
DEMO_PASSWORD=exam@123
GEMINI_API_KEY=
GEMINI_MODEL=
```

### 5. Run the Application

```bash
python run.py
```

Open your browser and visit:

```text
http://127.0.0.1:5000
```

The application will start, create the required database tables, and load the sample dataset on its first setup.

## 🗄️ PostgreSQL Setup

ExamSync supports both SQLite and PostgreSQL.

To use PostgreSQL:

1. Install PostgreSQL 16 or newer.
2. Create a database named `examsync`.
3. Open the `.env` file.
4. Add your PostgreSQL connection details.

Example:

```env
DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/examsync
```

5. Save the file and run the application:

```bash
python run.py
```

The application will create the required tables in PostgreSQL.

For more details, check **POSTGRES.md**.

## 🔐 Demo Login Details

Use these accounts to explore the application.

| User Role | Username |
|---|---|
| Admin | `admin` |
| Faculty | `F013` |
| Student | `CSE1-001` |

**Demo Password:**

```text
exam@123
```

These are sample credentials. Change them before using the application in a real environment.

## 🧪 Running Tests

The project includes tests to check important application features.

Run the following command:

```bash
python -m pytest -q
```

## 🤖 AI Assistant

ExamSync includes an AI assistant that helps users find information from available project documents.

It can work in two ways:

- **Without Gemini API:** Uses local BM25 keyword search to find relevant information.
- **With Gemini API:** Can use Google's Gemini model to generate more natural answers.

To enable Gemini, add your API key and model name to `.env`:

```env
GEMINI_API_KEY=YOUR_API_KEY
GEMINI_MODEL=YOUR_MODEL_NAME
```

The assistant can still work without a Gemini API key.

## ⚠️ Current Limitations

- The original dataset does not include subject credits. The system uses a default value of 3 until credits are entered.
- Ground-floor accommodation is the only special accommodation represented in the dataset.
- The AI assistant uses keyword-based BM25 search rather than advanced vector search.
- Some sample resources and notices are included for demonstration.
- Pending PULSE proposals are stored in memory and are lost when the application restarts.
- PDF upload functionality has not been fully tested.
- The Flask development server is intended for development, not production deployment.

## 🔮 Future Improvements

- Add more scheduling options and rules.
- Improve the AI assistant.
- Add more accommodation options.
- Improve reports and analytics.
- Add more testing and security features.
- Prepare the application for production deployment.

## 📚 Project Documentation

For additional information, check these files:

- `POSTGRES.md` – PostgreSQL setup instructions.
- `DECISIONS.md` – Explains the important technology and design choices.
- `data/dataset/README.txt` – Explains the dataset and its rules.

---

## ❤️ Made With Python

**ExamSync – Making Examination Management Easier, Faster, and More Organized.**