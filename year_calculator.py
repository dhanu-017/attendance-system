
from datetime import date


def calculate_year(batch_year, entry_type, current_year=None):
    """
    Calculate the current B.Tech year.

    batch_year: Year the student joined B.Tech.
    entry_type: 'regular' or 'lateral'
    current_year: Current calendar year.
    """

    if current_year is None:
        current_year = date.today().year

    batch_year = int(batch_year)
    entry_type = entry_type.strip().lower()

    if entry_type == "regular":
        admission_year = batch_year

    elif entry_type == "lateral":
        admission_year = batch_year

    else:
        raise ValueError(
            "Entry type must be 'regular' or 'lateral'."
        )

    # Regular students start in year 1.
    # Lateral students start in year 2.
    starting_year = 1 if entry_type == "regular" else 2

    year = starting_year + (current_year - admission_year)

    if year < starting_year:
        raise ValueError("Invalid admission batch year.")

    if year > 4:
        return 4

    return year


def get_year_name(year):
    """
    Convert numeric year into a readable name.
    """

    year_names = {
        1: "1st Year",
        2: "2nd Year",
        3: "3rd Year",
        4: "4th Year"
    }

    return year_names.get(year, "Unknown Year")


if __name__ == "__main__":
    current_year = 2026

    test_cases = [
        (2024, "regular"),
        (2025, "regular"),
        (2025, "lateral"),
        (2026, "lateral")
    ]

    print("Student Year Calculation")
    print("------------------------")

    for batch, entry in test_cases:
        year = calculate_year(
            batch,
            entry,
            current_year
        )

        print(
            f"Batch: {batch}, "
            f"Entry: {entry.title()}, "
            f"Year: {get_year_name(year)}"
        )