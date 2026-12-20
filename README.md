# ScrapGrid — 3 Rs Dispatch

> A FastAPI + SQLite civic waste classification, routing, and collection ticket tracking MVP built for the **AI for Civic Solutions Hackathon**.

![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-Database-003B57?logo=sqlite&logoColor=white)
![Status](https://img.shields.io/badge/Status-MVP-orange)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)

---

## Overview

**ScrapGrid** helps turn household and neighborhood scrap/waste reports into actionable collection tickets. Instead of dumping recyclable or reusable items into general municipal waste, the system classifies inputs under the **3 Rs framework** (Reduce, Reuse, Recycle) or Municipal disposal, routes them to the appropriate queue, and tracks pickup progress from creation to completion.

---

## Key Features

- **Ticket Creation & Routing:** Submit waste/scrap items with automatic category routing.
- **Quantity & Weight Modes:** Supports both item count and weight (`kg`) inputs.
- **Smart Queue Filtering:** Filter tickets by `All`, `Reduce`, `Reuse`, `Recycle`, and `Municipal`.
- **Collection Workflow:** Assign pickups and mark tickets as collected with live summary counters.
- **Lightweight Backend:** Built with FastAPI and SQLite for fast local execution and easy testing.

---

## Tech Stack

- **Backend:** Python, FastAPI, Uvicorn
- **Database:** SQLite / SQLAlchemy
- **Classification Logic:** Rule-based / filename-based MVP router

---

## Limitations & Responsible AI Disclosure

- **Simulated Data:** All location, buyer, and ticket entries (e.g., North Nazimabad / Surjani Town demo records) are **simulated/seeded data** for demonstration purposes. This is not an official government deployment.
- **Rule-Based MVP Logic:** The current version uses deterministic rule-based / filename-based classification rather than a live trained computer-vision model.
- **Planned AI Upgrade:** Integration of a lightweight ML/vision model for automated photo-based scrap classification is planned for future iterations.

---

---

## Contributing

Contributions, issues, and feature requests are welcome. Feel free to open an issue or submit a pull request if you'd like to help improve ScrapGrid.

---

## License

This project is licensed under the [MIT License](LICENSE).

---

## Author

**Amna Khurram Ali Siddiqui**  
GitHub: [@Amna-Siddiqui-651](https://github.com/Amna-Siddiqui-651)

---

## Local Setup & Run

```bash
# 1. Clone the repository
git clone [https://github.com/Amna-Siddiqui-651/scrapgrid-mvp.git](https://github.com/Amna-Siddiqui-651/scrapgrid-mvp.git)
cd scrapgrid-mvp

# 2. Create and activate a virtual environment (optional)
python -m venv venv
# Windows:
venv\Scripts\activate
# macOS/Linux:
source venv/bin/activate

# 3. Install dependencies
pip install fastapi uvicorn sqlalchemy

# 4. Run the server
uvicorn main:app --reload
