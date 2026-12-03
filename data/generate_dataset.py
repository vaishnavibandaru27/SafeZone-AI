"""
Generate a realistic benchmark dataset of historical public safety incidents for testing,
model training, and geospatial risk modeling.
Clearly labeled as: 'Synthetic Demonstration Dataset (Historical Pattern Simulation)'
"""
import csv
import random
import datetime
import math

# Realistic clusters around metropolitan coordinates (e.g., Delhi NCR / Urban Hubs)
# Each cluster has a base coordinate, a risk tendency (high/med/low), and descriptions
CLUSTERS = [
    {
        "name": "Central Metro Interchange",
        "lat": 28.6328,
        "lng": 77.2197,
        "radius_deg": 0.025,
        "weight": 0.22,
        "night_bias": 0.70,
        "base_severity": 2.5
    },
    {
        "name": "North University & Transit Ring",
        "lat": 28.6900,
        "lng": 77.2100,
        "radius_deg": 0.020,
        "weight": 0.18,
        "night_bias": 0.60,
        "base_severity": 2.0
    },
    {
        "name": "South Market & Suburb Outer Ring",
        "lat": 28.5355,
        "lng": 77.2410,
        "radius_deg": 0.030,
        "weight": 0.20,
        "night_bias": 0.65,
        "base_severity": 2.2
    },
    {
        "name": "East Peripheral Industrial Corridor",
        "lat": 28.6180,
        "lng": 77.3050,
        "radius_deg": 0.028,
        "weight": 0.25,
        "night_bias": 0.80,
        "base_severity": 3.0
    },
    {
        "name": "West Residential & Green Belt",
        "lat": 28.6400,
        "lng": 77.1200,
        "radius_deg": 0.025,
        "weight": 0.15,
        "night_bias": 0.45,
        "base_severity": 1.6
    }
]

INCIDENT_TYPES = [
    {"type": "Eve-teasing / Catcalling", "severity_range": (1, 2), "prob": 0.24, "desc": "Repeated catcalling and derogatory remarks at bus shelter."},
    {"type": "Verbal Harassment", "severity_range": (1, 3), "prob": 0.18, "desc": "Aggressive verbal confrontation and lewd comments by passerby."},
    {"type": "Physical Stalking", "severity_range": (2, 4), "prob": 0.16, "desc": "Individual followed commuter on foot for over 400 meters toward alleyway."},
    {"type": "Snatching / Bag Robbery", "severity_range": (2, 4), "prob": 0.15, "desc": "Two-wheeler pillion rider snatched purse during late evening commute."},
    {"type": "Unlit Street / Blind Spot Hazard", "severity_range": (1, 2), "prob": 0.11, "desc": "Broken street lighting creating zero-visibility blind corridor."},
    {"type": "Suspicious Loitering / Intimidation", "severity_range": (1, 3), "prob": 0.10, "desc": "Group of unidentified individuals blocking walkway and intimidating commuters."},
    {"type": "Attempted Physical Assault", "severity_range": (3, 4), "prob": 0.06, "desc": "Attempted physical grab and harassment near poorly lit underpass."}
]

def generate_incidents(num_records=750, output_path="data/incidents.csv"):
    random.seed(42)
    start_date = datetime.date(2025, 1, 1)
    end_date = datetime.date(2026, 3, 31)
    day_range = (end_date - start_date).days

    records = []
    
    for i in range(1, num_records + 1):
        # Pick cluster
        weights = [c["weight"] for c in CLUSTERS]
        cluster = random.choices(CLUSTERS, weights=weights, k=1)[0]

        # Offset with normal distribution around cluster center
        lat_offset = random.gauss(0, cluster["radius_deg"] / 2.2)
        lng_offset = random.gauss(0, cluster["radius_deg"] / 2.2)
        lat = round(cluster["lat"] + lat_offset, 6)
        lng = round(cluster["lng"] + lng_offset, 6)

        # Date
        random_days = random.randint(0, day_range)
        incident_date = start_date + datetime.timedelta(days=random_days)

        # Time based on night bias
        if random.random() < cluster["night_bias"]:
            # Night or late evening: 19:00 - 05:00
            hour = random.choice([19, 20, 21, 22, 23, 0, 1, 2, 3, 4])
        else:
            # Daytime: 06:00 - 18:00
            hour = random.randint(6, 18)
        minute = random.randint(0, 59)
        incident_time = f"{hour:02d}:{minute:02d}:00"

        # Incident type
        type_weights = [t["prob"] for t in INCIDENT_TYPES]
        inc_type_data = random.choices(INCIDENT_TYPES, weights=type_weights, k=1)[0]
        
        # Severity
        min_sev, max_sev = inc_type_data["severity_range"]
        # bias slightly if night
        sev = random.randint(min_sev, max_sev)
        if hour in [22, 23, 0, 1, 2, 3] and sev < 4 and random.random() < 0.35:
            sev += 1

        record = {
            "incident_id": i,
            "incident_type": inc_type_data["type"],
            "latitude": lat,
            "longitude": lng,
            "severity": sev,
            "date": incident_date.strftime("%Y-%m-%d"),
            "time": incident_time,
            "description": inc_type_data["desc"] + f" (Reported near {cluster['name']})",
            "source": "Synthetic Demonstration Dataset (Historical Pattern Simulation)"
        }
        records.append(record)

    # Write to CSV
    fieldnames = ["incident_id", "incident_type", "latitude", "longitude", "severity", "date", "time", "description", "source"]
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)

    print(f"Generated {len(records)} incident records saved to {output_path}")

if __name__ == "__main__":
    generate_incidents()
