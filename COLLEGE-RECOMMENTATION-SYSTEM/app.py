import pandas as pd
import numpy as np
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import LabelEncoder
import os
import warnings
warnings.filterwarnings('ignore')

app = Flask(__name__, static_folder='frontend')
CORS(app)

# ─── Load & preprocess dataset ────────────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATASET_PATH = os.path.join(BASE_DIR, '..', 'tnea_colleges_dataset.csv')

df = pd.read_csv(DATASET_PATH)

# Community cutoff column mapping
COMMUNITY_CUTOFF_MAP = {
    'OC':  'cutoff_2024_oc',
    'BC':  'cutoff_2024_bc',
    'MBC': 'cutoff_2024_mbc',
    'SC':  'cutoff_2024_sc',
    'ST':  'cutoff_2024_sc',   # Use SC cutoff as approximation for ST
}

# Department → intake column mapping
DEPT_INTAKE_MAP = {
    'CSE':   'cse_intake',
    'IT':    'it_intake',
    'ECE':   'ece_intake',
    'EEE':   'eee_intake',
    'MECH':  'mech_intake',
    'CIVIL': 'civil_intake',
    'AI&DS': 'ai_ds_intake',
}

# Unique districts for location filter
ALL_DISTRICTS = sorted(df['district'].dropna().unique().tolist())
ALL_DEPTS     = list(DEPT_INTAKE_MAP.keys())
ALL_COMMUNITIES = list(COMMUNITY_CUTOFF_MAP.keys())
ALL_TYPES = sorted(df['college_type'].dropna().unique().tolist())

# ─── Train Random Forest ───────────────────────────────────────────────────────
def build_training_data():
    records = []
    for _, row in df.iterrows():
        for community, cutoff_col in COMMUNITY_CUTOFF_MAP.items():
            for dept, intake_col in DEPT_INTAKE_MAP.items():
                if pd.notna(row[intake_col]) and row[intake_col] > 0:
                    if pd.notna(row[cutoff_col]):
                        records.append({
                            'community':   community,
                            'department':  dept,
                            'district':    row['district'],
                            'college_type': row['college_type'],
                            'cutoff_threshold': row[cutoff_col],
                            'placement_pct':    row.get('placement_percentage', 0) or 0,
                            'college_code':     row['college_code'],
                        })
    return pd.DataFrame(records)

train_df = build_training_data()

le_community = LabelEncoder()
le_dept      = LabelEncoder()
le_district  = LabelEncoder()
le_type      = LabelEncoder()

train_df['community_enc']  = le_community.fit_transform(train_df['community'])
train_df['dept_enc']       = le_dept.fit_transform(train_df['department'])
train_df['district_enc']   = le_district.fit_transform(train_df['district'])
train_df['type_enc']       = le_type.fit_transform(train_df['college_type'])

FEATURES = ['community_enc', 'dept_enc', 'district_enc', 'type_enc',
            'cutoff_threshold', 'placement_pct']

X = train_df[FEATURES]
y = train_df['college_code']

rf_model = RandomForestClassifier(n_estimators=200, random_state=42, n_jobs=-1)
rf_model.fit(X, y)

print("✅ Random Forest model trained successfully!")
print(f"   Training samples : {len(X)}")
print(f"   Colleges covered : {df['college_code'].nunique()}")


# ─── Prediction helper ────────────────────────────────────────────────────────
def predict_colleges(cutoff: float, community: str, department: str,
                     location: str, top_n: int = 15):
    """Return a ranked list of matching colleges."""
    community  = community.upper().strip()
    department = department.upper().strip()

    cutoff_col = COMMUNITY_CUTOFF_MAP.get(community, 'cutoff_2024_oc')
    intake_col = DEPT_INTAKE_MAP.get(department)

    # --- Filter eligible colleges from dataset directly ---
    eligible = df[
        (df[cutoff_col] <= cutoff) &                       # student qualifies
        (df[intake_col].notna()) & (df[intake_col] > 0)   # dept exists
    ].copy()

    if location and location.lower() not in ('any', 'all', ''):
        eligible = eligible[
            eligible['district'].str.lower() == location.lower()
        ]

    if eligible.empty:
        return []

    # --- Run RF to get probability scores for each eligible college ---
    # Encode inputs (handle unseen labels gracefully)
    def safe_encode(le, val):
        if val in le.classes_:
            return le.transform([val])[0]
        return 0  # fallback

    results = []
    for _, row in eligible.iterrows():
        comm_enc = safe_encode(le_community, community)
        dept_enc = safe_encode(le_dept, department)
        dist_enc = safe_encode(le_district, row['district'])
        type_enc = safe_encode(le_type, row['college_type'])
        cutoff_thresh = row[cutoff_col]
        placement_pct = row.get('placement_percentage', 0) or 0

        feat = np.array([[comm_enc, dept_enc, dist_enc, type_enc,
                          cutoff_thresh, placement_pct]])
        proba = rf_model.predict_proba(feat)[0]
        classes = rf_model.classes_

        # Score = probability assigned to this specific college
        code = row['college_code']
        if code in classes:
            idx = np.where(classes == code)[0][0]
            rf_score = float(proba[idx])
        else:
            rf_score = 0.0

        # Composite score: RF prob + normalized cutoff margin + placement bonus
        cutoff_margin = max(0, cutoff - cutoff_thresh) / 200.0
        placement_bonus = placement_pct / 100.0
        composite = (rf_score * 0.5) + (cutoff_margin * 0.3) + (placement_bonus * 0.2)

        results.append({
            'college_code':    int(code),
            'college_name':    row['college_name'],
            'district':        row['district'],
            'city':            row['city'],
            'college_type':    row['college_type'],
            'accreditation':   row['accreditation'] if pd.notna(row['accreditation']) else 'NA',
            'cutoff_required': round(float(cutoff_thresh), 2),
            'cutoff_margin':   round(float(cutoff - cutoff_thresh), 2),
            'placement_pct':   round(float(placement_pct), 1),
            'highest_package': round(float(row.get('highest_package', 0) or 0), 2),
            'average_package': round(float(row.get('average_package', 0) or 0), 2),
            'hostel_available': str(row.get('hostel_available', 'No')),
            'nirf_rank':       str(row.get('nirf_rank', 'NA')),
            'dept_intake':     int(row[intake_col]),
            'score':           round(composite, 6),
        })

    results.sort(key=lambda x: x['score'], reverse=True)
    return results[:top_n]


# ─── API Routes ───────────────────────────────────────────────────────────────
@app.route('/api/predict', methods=['POST'])
def predict():
    data = request.get_json()
    try:
        cutoff     = float(data.get('cutoff', 0))
        community  = str(data.get('community', 'OC'))
        department = str(data.get('department', 'CSE'))
        location   = str(data.get('location', ''))
        top_n      = int(data.get('top_n', 15))

        if not (0 <= cutoff <= 200):
            return jsonify({'error': 'Cutoff must be between 0 and 200'}), 400

        colleges = predict_colleges(cutoff, community, department, location, top_n)
        return jsonify({
            'success': True,
            'count':   len(colleges),
            'colleges': colleges,
            'inputs': {
                'cutoff':     cutoff,
                'community':  community,
                'department': department,
                'location':   location,
            }
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/metadata', methods=['GET'])
def metadata():
    return jsonify({
        'districts':   ALL_DISTRICTS,
        'departments': ALL_DEPTS,
        'communities': ALL_COMMUNITIES,
        'college_types': ALL_TYPES,
    })


@app.route('/api/stats', methods=['GET'])
def stats():
    return jsonify({
        'total_colleges': int(len(df)),
        'total_districts': int(df['district'].nunique()),
        'avg_placement': round(float(df['placement_percentage'].mean()), 1),
    })


# ─── Serve frontend ───────────────────────────────────────────────────────────
@app.route('/', defaults={'path': ''})
@app.route('/<path:path>')
def serve(path):
    if path and os.path.exists(os.path.join(app.static_folder, path)):
        return send_from_directory(app.static_folder, path)
    return send_from_directory(app.static_folder, 'index.html')


if __name__ == '__main__':
    print("🚀 Starting TNEA College Prediction System...")
    app.run(debug=True, port=5000)
