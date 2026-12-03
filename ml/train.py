"""
Model Training and Comparison Pipeline.
Trains and compares:
1. Logistic Regression
2. Decision Tree
3. Random Forest

Evaluates on: Accuracy, Precision, Recall, and F1-score.
Selects the best performing model (prioritizing Recall and F1 for safety risk awareness).
Saves model artifacts and persists evaluation logs.
"""
import os
import json
import joblib
import numpy as np
import pandas as pd
import sys
from pathlib import Path
ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score

from backend.config import Config
from ml.preprocessing import clean_incident_data, generate_training_dataset
from ml.feature_engineering import FEATURE_COLUMNS
from backend.database import query_db

def train_and_compare_models():
    if os.getenv("ALLOW_SYNTHETIC_RESEARCH") != "1":
        raise RuntimeError("Synthetic benchmark only; set ALLOW_SYNTHETIC_RESEARCH=1 for offline research, never for live safety predictions.")
    print("=" * 65)
    print("   AI WOMEN'S SAFETY RISK: ML TRAINING & BENCHMARKING PIPELINE")
    print("=" * 65)

    # 1. Load and clean incident data
    print(f"[*] Loading raw incident records from: {Config.INCIDENTS_CSV_PATH}")
    incidents_df = clean_incident_data(Config.INCIDENTS_CSV_PATH)
    print(f"[+] Loaded {len(incidents_df)} clean incidents.")

    # 2. Generate Spatiotemporal Feature Dataset
    print("[*] Generating spatiotemporal feature vectors...")
    dataset_df = generate_training_dataset(incidents_df, num_samples=2000, random_seed=42)
    print(f"[+] Feature dataset prepared with {len(dataset_df)} instances.")

    X = dataset_df[FEATURE_COLUMNS]
    y = dataset_df["target_risk_class"]

    # 3. Stratified Train / Test Split (80% train, 20% test)
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, random_state=42, stratify=y
    )
    print(f"[*] Train set size: {len(X_train)} | Test set size: {len(X_test)}")

    # 4. Standard Scaler
    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)

    # 5. Model Candidates
    candidate_models = {
        "Logistic Regression": {
            "model": LogisticRegression(random_state=42, max_iter=1000, class_weight="balanced"),
            "scaled": True
        },
        "Decision Tree": {
            "model": DecisionTreeClassifier(random_state=42, max_depth=7, min_samples_leaf=4, class_weight="balanced"),
            "scaled": False
        },
        "Random Forest": {
            "model": RandomForestClassifier(n_estimators=120, max_depth=8, random_state=42, class_weight="balanced"),
            "scaled": False
        }
    }

    results = []
    print("\n[*] Training and evaluating candidate models:")
    print("-" * 65)
    print(f"{'Algorithm':<22} | {'Accuracy':<9} | {'Precision':<9} | {'Recall':<9} | {'F1-Score':<9}")
    print("-" * 65)

    best_score = -1.0
    best_algo_name = None
    best_model_obj = None

    for name, config in candidate_models.items():
        clf = config["model"]
        is_scaled = config["scaled"]

        X_tr = X_train_scaled if is_scaled else X_train
        X_te = X_test_scaled if is_scaled else X_test

        # Train
        clf.fit(X_tr, y_train)

        # Predict
        preds = clf.predict(X_te)

        acc = float(accuracy_score(y_test, preds))
        prec = float(precision_score(y_test, preds, zero_division=0))
        rec = float(recall_score(y_test, preds, zero_division=0))
        f1 = float(f1_score(y_test, preds, zero_division=0))

        print(f"{name:<22} | {acc:.4f}    | {prec:.4f}    | {rec:.4f}    | {f1:.4f}")

        # In safety risk estimation, Missing a high risk area (False Negative) is much more dangerous than a false alarm.
        # Therefore, we prioritize Recall while maintaining high F1: composite_score = (0.6 * recall) + (0.4 * f1)
        composite_score = (0.6 * rec) + (0.4 * f1)

        model_eval_data = {
            "algorithm": name,
            "accuracy": round(acc, 4),
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1_score": round(f1, 4),
            "composite_score": round(composite_score, 4),
            "is_scaled": is_scaled
        }
        results.append(model_eval_data)

        if composite_score > best_score:
            best_score = composite_score
            best_algo_name = name
            best_model_obj = clf

    print("-" * 65)
    print(f"[!] Selected Model: '{best_algo_name}' (Composite Safety Metric: {best_score:.4f})")

    # Mark selection
    for r in results:
        r["is_selected"] = (r["algorithm"] == best_algo_name)

    # 6. Save Artifacts
    os.makedirs(os.path.dirname(Config.MODEL_PATH), exist_ok=True)
    joblib.dump(best_model_obj, Config.MODEL_PATH)
    joblib.dump(scaler, Config.SCALER_PATH)

    metrics_payload = {
        "dataset_size": len(dataset_df),
        "feature_count": len(FEATURE_COLUMNS),
        "feature_names": FEATURE_COLUMNS,
        "selected_model": best_algo_name,
        "models_evaluated": results,
        "evaluation_criteria": "Recall-Prioritized Composite Score (0.6 * Recall + 0.4 * F1-score)"
    }

    with open(Config.METRICS_PATH, "w", encoding="utf-8") as f:
        json.dump(metrics_payload, f, indent=4)

    print(f"[+] Model saved to: {Config.MODEL_PATH}")
    print(f"[+] Scaler saved to: {Config.SCALER_PATH}")
    print(f"[+] Metrics saved to: {Config.METRICS_PATH}")

    # 7. Persist evaluation metrics to database table
    try:
        # Clear previous evaluations
        query_db("DELETE FROM model_evaluations", commit=True)
        for r in results:
            query_db(
                "INSERT INTO model_evaluations (algorithm, accuracy, precision_score, recall_score, f1_score, is_selected) VALUES (%s, %s, %s, %s, %s, %s)",
                (r["algorithm"], r["accuracy"], r["precision"], r["recall"], r["f1_score"], 1 if r["is_selected"] else 0),
                commit=True
            )
        print("[+] Evaluation benchmarks logged into database 'model_evaluations' table.")
    except Exception as e:
        print(f"[!] Note: Database log skipped: {e}")

    return metrics_payload

if __name__ == "__main__":
    train_and_compare_models()
