"""
=======================================================================================
 EV BATTERY SIZING TOOL / CALCULATOR
=======================================================================================
 Description :
    This tool calculates the key sizing parameters of an Electric Vehicle (EV)
    battery pack based on vehicle-level and cell-level inputs.

 How it works :
    1. Default input values are stored in "input.json" (auto-created if missing).
    2. The tool shows the default value for every input in the prompt.
    3. The user can either:
         - Press ENTER to accept the default value shown, OR
         - Type a new value to override the default.
    4. All inputs are validated (numeric check + range check as specified).
       Invalid entries are rejected with an error message and the user is
       asked to re-enter the value.
    5. The tool computes and displays the battery pack sizing results.
    6. Results are also saved to "output.json" for reference / download.

 Author  : Claude (Anthropic)
=======================================================================================
"""

import json
import math
import os

# ---------------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------------
INPUT_FILE = "input.json"
OUTPUT_FILE = "output.json"

# Assumed average vehicle speed (km/h), used only to convert the constant
# Auxiliary Power (W) load into an energy value (Wh) over the driving range.
# This is a standard simplifying assumption used in EV energy sizing
# calculations when trip duration is not explicitly provided.
ASSUMED_AVERAGE_SPEED_KMPH = 40

# Default values used to auto-generate input.json if it does not already exist.
DEFAULT_INPUTS = {
    "auxiliary_power_w": 500,
    "driveline_efficiency_pct": 90,
    "vehicle_range_km": 200,
    "target_pack_voltage_v": 400,
    "energy_consumption_wh_per_km": 150,
    "motor_peak_power_kw": 100,
    "motor_continuous_power_kw": 50,
    "cell_capacity_ah": 50,
    "cell_nominal_voltage_v": 3.7,
    "cell_min_voltage_v": 3.0,
    "cell_max_voltage_v": 4.2,
    "allowable_c_rate": 2,
    "min_soc_pct": 10,
    "max_soc_pct": 90
}

# Each entry defines: (Field label, key in dict, min allowed value or None,
#                      max allowed value or None, whether strictly > 0 required)
# min/max are used for range validation as specified in the requirements.
INPUT_SPECS = [
    ("Auxiliary Power (W)",                 "auxiliary_power_w",            None, None, False),
    ("Driveline Efficiency (%)",            "driveline_efficiency_pct",     0,    100,  False),
    ("Vehicle Range (km)",                  "vehicle_range_km",             0,    None, True),
    ("Target Battery Pack Voltage (V)",     "target_pack_voltage_v",        None, None, False),
    ("Energy Consumption (Wh/km)",          "energy_consumption_wh_per_km", 0,    None, True),
    ("Motor Peak Power (kW)",               "motor_peak_power_kw",          0,    None, True),
    ("Motor Continuous Power (kW)",         "motor_continuous_power_kw",    0,    None, True),
    ("Cell Capacity (Ah)",                  "cell_capacity_ah",             0,    None, True),
    ("Cell Nominal Voltage (V)",            "cell_nominal_voltage_v",       None, None, False),
    ("Cell Minimum Voltage (V)",            "cell_min_voltage_v",           0,    None, True),
    ("Cell Maximum Voltage (V)",            "cell_max_voltage_v",           0,    None, True),
    ("Allowable C-Rate",                    "allowable_c_rate",             0,    None, True),
    ("Minimum SOC Window (%)",              "min_soc_pct",                  0,    100,  True),
    ("Maximum SOC Window (%)",              "max_soc_pct",                  0,    100,  True),
]


# ---------------------------------------------------------------------------------
# Utility Functions
# ---------------------------------------------------------------------------------
def load_or_create_input_file():
    """
    Load input.json if it exists, otherwise create it with default values.
    Returns a dictionary of default/last-used input values.
    """
    if not os.path.exists(INPUT_FILE):
        with open(INPUT_FILE, "w") as f:
            json.dump(DEFAULT_INPUTS, f, indent=4)
        print(f"'{INPUT_FILE}' not found. A new file has been created with default values.\n")

    try:
        with open(INPUT_FILE, "r") as f:
            data = json.load(f)
        # Ensure all required keys exist; fall back to defaults for any missing key.
        for key, value in DEFAULT_INPUTS.items():
            if key not in data:
                data[key] = value
        return data
    except (json.JSONDecodeError, OSError) as e:
        print(f"Warning: Could not read '{INPUT_FILE}' ({e}). Using built-in defaults instead.\n")
        return DEFAULT_INPUTS.copy()


def get_user_input(label, default_value, min_val=None, max_val=None, strictly_positive=False):
    """
    Prompt the user for a numeric input, showing the default value.
    - Pressing ENTER (empty input) keeps the default value.
    - Validates that the entry is numeric and within the specified range.
    - Re-prompts on invalid input until a valid value is entered.
    """
    while True:
        user_entry = input(f"{label} [default = {default_value}]: ").strip()

        # If user presses Enter without typing anything, keep the default value.
        if user_entry == "":
            value = default_value
        else:
            try:
                value = float(user_entry)
            except ValueError:
                print("  -> Invalid input. Please enter a numeric value.\n")
                continue

        # Range / positivity validation as required by the specifications.
        if strictly_positive and value <= 0:
            print("  -> Invalid input. Value must be greater than 0.\n")
            continue
        if min_val is not None and value < min_val:
            print(f"  -> Invalid input. Value must be greater than or equal to {min_val}.\n")
            continue
        if max_val is not None and value > max_val:
            print(f"  -> Invalid input. Value must be less than or equal to {max_val}.\n")
            continue

        return value


def collect_inputs(defaults):
    """
    Loop through all defined input specs, prompt the user for each,
    and return the final validated set of inputs as a dictionary.
    """
    print("=" * 75)
    print(" EV BATTERY SIZING TOOL - Enter inputs below (press ENTER to keep default)")
    print("=" * 75)

    collected = {}
    for label, key, min_val, max_val, strictly_positive in INPUT_SPECS:
        default_value = defaults.get(key, DEFAULT_INPUTS[key])
        collected[key] = get_user_input(label, default_value, min_val, max_val, strictly_positive)

    # Extra cross-field validation: Max SOC must be greater than Min SOC,
    # and Cell Max Voltage must be greater than Cell Min Voltage.
    while collected["max_soc_pct"] <= collected["min_soc_pct"]:
        print("\n  -> Invalid input. Maximum SOC must be greater than Minimum SOC. Please re-enter.\n")
        collected["min_soc_pct"] = get_user_input(
            "Minimum SOC Window (%)", defaults["min_soc_pct"], 0, 100, True)
        collected["max_soc_pct"] = get_user_input(
            "Maximum SOC Window (%)", defaults["max_soc_pct"], 0, 100, True)

    while collected["cell_max_voltage_v"] <= collected["cell_min_voltage_v"]:
        print("\n  -> Invalid input. Cell Max Voltage must be greater than Cell Min Voltage. Please re-enter.\n")
        collected["cell_min_voltage_v"] = get_user_input(
            "Cell Minimum Voltage (V)", defaults["cell_min_voltage_v"], 0, None, True)
        collected["cell_max_voltage_v"] = get_user_input(
            "Cell Maximum Voltage (V)", defaults["cell_max_voltage_v"], 0, None, True)

    return collected


# ---------------------------------------------------------------------------------
# Core Calculation Logic
# ---------------------------------------------------------------------------------
def calculate_battery_sizing(inputs):
    """
    Perform all EV battery sizing calculations based on validated inputs.
    Returns a dictionary of computed output values.
    """
    aux_power_w = inputs["auxiliary_power_w"]
    driveline_efficiency = inputs["driveline_efficiency_pct"] / 100.0
    vehicle_range_km = inputs["vehicle_range_km"]
    target_pack_voltage_v = inputs["target_pack_voltage_v"]
    energy_consumption_wh_per_km = inputs["energy_consumption_wh_per_km"]
    cell_capacity_ah = inputs["cell_capacity_ah"]
    cell_nominal_voltage_v = inputs["cell_nominal_voltage_v"]
    cell_min_voltage_v = inputs["cell_min_voltage_v"]
    cell_max_voltage_v = inputs["cell_max_voltage_v"]
    min_soc_pct = inputs["min_soc_pct"]
    max_soc_pct = inputs["max_soc_pct"]

    # ---- Step 1: Driving energy required for the target range ----
    # Accounts for driveline efficiency losses (motor, gearbox, inverter etc.)
    driving_energy_wh = (vehicle_range_km * energy_consumption_wh_per_km) / driveline_efficiency

    # ---- Step 2: Auxiliary energy consumed over the trip duration ----
    # Trip duration is estimated using the assumed average speed.
    trip_duration_hours = vehicle_range_km / ASSUMED_AVERAGE_SPEED_KMPH
    auxiliary_energy_wh = aux_power_w * trip_duration_hours

    # ---- Step 3: Usable energy required to complete the given range ----
    usable_energy_wh = driving_energy_wh + auxiliary_energy_wh

    # ---- Step 4: SOC window (Depth of Discharge) ----
    soc_window_fraction = (max_soc_pct - min_soc_pct) / 100.0

    # ---- Step 5: Total battery energy required (including SOC buffer) ----
    total_battery_energy_wh = usable_energy_wh / soc_window_fraction

    # ---- Step 6: Number of cells in series (based on target pack voltage) ----
    cells_in_series = math.ceil(target_pack_voltage_v / cell_nominal_voltage_v)

    # ---- Step 7: Battery pack capacity required (Ah) ----
    battery_pack_capacity_ah = total_battery_energy_wh / target_pack_voltage_v

    # ---- Step 8: Number of cells in parallel (based on required capacity) ----
    cells_in_parallel = math.ceil(battery_pack_capacity_ah / cell_capacity_ah)

    # ---- Step 9: Total number of cells ----
    total_cells = cells_in_series * cells_in_parallel

    # ---- Step 10: Energy per cell ----
    energy_per_cell_wh = cell_nominal_voltage_v * cell_capacity_ah

    # ---- Step 11: Battery pack voltage range (based on cell min/max voltage) ----
    pack_voltage_min_v = cells_in_series * cell_min_voltage_v
    pack_voltage_max_v = cells_in_series * cell_max_voltage_v

    # ---- Step 12: Recalculate actual pack capacity based on final parallel count ----
    actual_pack_capacity_ah = cells_in_parallel * cell_capacity_ah

    results = {
        "Battery Pack Voltage Range (V)": f"{pack_voltage_min_v:.2f} - {pack_voltage_max_v:.2f}",
        "Battery Pack Capacity (Ah)": round(actual_pack_capacity_ah, 2),
        "Total Battery Energy Required (Wh)": round(total_battery_energy_wh, 2),
        "Number of Cells in Series": cells_in_series,
        "Number of Cells in Parallel": cells_in_parallel,
        "Total Number of Cells": total_cells,
        "Total Energy per Cell (Wh)": round(energy_per_cell_wh, 2),
        "Usable Energy (Wh)": round(usable_energy_wh, 2),
    }
    return results


# ---------------------------------------------------------------------------------
# Main Program
# ---------------------------------------------------------------------------------
def main():
    # Step 1: Load defaults from input.json (create the file if it does not exist).
    defaults = load_or_create_input_file()

    # Step 2: Collect and validate user inputs (defaults shown, overridable).
    user_inputs = collect_inputs(defaults)

    # Step 3: Save the latest inputs back to input.json so they become the
    # new defaults for the next run.
    with open(INPUT_FILE, "w") as f:
        json.dump(user_inputs, f, indent=4)

    # Step 4: Run the battery sizing calculations.
    try:
        results = calculate_battery_sizing(user_inputs)
    except ZeroDivisionError:
        print("\nError: A division by zero occurred during calculation. "
              "Please check Driveline Efficiency, Target Pack Voltage, "
              "Cell Capacity and SOC Window inputs.")
        return

    # Step 5: Display the results.
    print("\n" + "=" * 75)
    print(" BATTERY SIZING RESULTS")
    print("=" * 75)
    for key, value in results.items():
        print(f"{key:<38}: {value}")
    print("=" * 75)

    # Step 6: Save results to output.json for download / reference.
    with open(OUTPUT_FILE, "w") as f:
        json.dump(results, f, indent=4)
    print(f"\nResults saved to '{OUTPUT_FILE}'. Inputs saved to '{INPUT_FILE}'.")


if __name__ == "__main__":
    main()
