# ==============================================================================
# Google Colab XGBoost Optimizer for FundedNext Instant Trading Bot
# ==============================================================================
# 
# INSTRUCTIONS FOR GOOGLE COLAB:
# 1. Open Google Colab (colab.research.google.com) and create a New Notebook.
# 2. Copy and paste this entire script into a single cell.
# 3. On the left sidebar in Colab, click the "Folder" icon (Files).
# 4. Upload your `trades_dataset.csv` file from your local `data` folder into Colab.
# 5. Run the cell.
# 6. Once it finishes, it will generate an `ai_filter_optimized.json` file.
# 7. Download that .json file, rename it to `ai_filter.json`, and replace the one in your local bot folder!
# 
# NOTE: You may need to run `!pip install optuna xgboost scikit-learn pandas` in a cell above this one if Colab doesn't have them pre-installed.

import pandas as pd
import numpy as np
import xgboost as xgb
from sklearn.model_selection import train_test_split, cross_val_score
from sklearn.metrics import accuracy_score, precision_score, classification_report
import optuna
import warnings
warnings.filterwarnings('ignore')

# --- 1. Load Dataset ---
print("Loading dataset...")
try:
    df = pd.read_csv('trades_dataset.csv')
except FileNotFoundError:
    print("ERROR: Please upload 'trades_dataset.csv' to the Colab files section first!")
    import sys; sys.exit()

# Features and Target
X = df[['rsi', 'atr', 'hour', 'dayofweek', 'dist_ema50', 'dist_ema200', 'fvg_size', 'is_buy']]
y = df['target']

# Split Data (80% train, 20% test)
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)
print(f"Data split complete. Training on {len(X_train)} samples, testing on {len(X_test)} samples.")

# --- 2. Hyperparameter Optimization using Optuna ---
print("\nStarting Hyperparameter Optimization...")

def objective(trial):
    param = {
        'verbosity': 0,
        'objective': 'binary:logistic',
        'eval_metric': 'logloss',
        # Optuna will try different values for these hyperparameters
        'n_estimators': trial.suggest_int('n_estimators', 50, 300),
        'max_depth': trial.suggest_int('max_depth', 3, 10),
        'learning_rate': trial.suggest_float('learning_rate', 0.01, 0.3, log=True),
        'subsample': trial.suggest_float('subsample', 0.5, 1.0),
        'colsample_bytree': trial.suggest_float('colsample_bytree', 0.5, 1.0),
        'gamma': trial.suggest_float('gamma', 0, 5),
        'min_child_weight': trial.suggest_int('min_child_weight', 1, 10),
        'random_state': 42
    }
    
    model = xgb.XGBClassifier(**param)
    
    # We use Cross-Validation to get a robust score. 
    # We optimize for 'precision' because for a trading bot, we want to minimize false positives (bad trades).
    scores = cross_val_score(model, X_train, y_train, cv=5, scoring='precision')
    return scores.mean()

# Create a study object and optimize the objective function
study = optuna.create_study(direction='maximize')
study.optimize(objective, n_trials=50)  # Change n_trials to 100 or 200 for a deeper search

print("\n--- Optimization Finished ---")
print("Best Hyperparameters:", study.best_trial.params)
print("Best CV Precision:", study.best_trial.value)

# --- 3. Train Final Model with Best Parameters ---
print("\nTraining Final Model with optimized parameters...")
best_params = study.best_trial.params
best_params['random_state'] = 42

final_model = xgb.XGBClassifier(**best_params)
final_model.fit(X_train, y_train)

# --- 4. Evaluate Final Model ---
y_pred = final_model.predict(X_test)
acc = accuracy_score(y_test, y_pred)
prec = precision_score(y_test, y_pred)

print("\n--- Final Model Evaluation on Test Set ---")
print(f"Accuracy:  {acc * 100:.2f}%")
print(f"Precision: {prec * 100:.2f}% (Percentage of trades predicted as WIN that actually WON)")
print("\nClassification Report:")
print(classification_report(y_test, y_pred))

# --- 5. Save the Model ---
model_filename = 'ai_filter_optimized.json'
final_model.save_model(model_filename)
print(f"\nModel saved successfully as: {model_filename}")
print("Please download this file from the left sidebar and move it to your bot's folder as 'ai_filter.json'")
