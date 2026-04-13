const form = document.getElementById('predictForm');
const cutoffInput = document.getElementById('cutoff');
const cutoffSlider = document.getElementById('cutoffSlider');
const communitySelect = document.getElementById('community');
const departmentInput = document.getElementById('department');
const locationSelect = document.getElementById('location');
const predictBtn = document.getElementById('predictBtn');
const resultsSection = document.getElementById('resultsSection');
const cardsGrid = document.getElementById('cardsGrid');
const resultsBanner = document.getElementById('resultsBanner');
const bannerTitle = document.getElementById('bannerTitle');
const bannerSub = document.getElementById('bannerSub');
const resetBtn = document.getElementById('resetBtn');
const emptyState = document.getElementById('emptyState');
const filterChips = document.getElementById('filterChips');
const sortSelect = document.getElementById('sortSelect');
const toast = document.getElementById('toast');
const countPills = document.querySelectorAll('.count-pill');
const deptButtons = document.querySelectorAll('.dept-btn');
const fieldDepartment = document.getElementById('field-department');

let currentResults = [];
let currentFilter = 'all';
let currentSort = 'score';
let topN = 10;
let selectedDepartment = '';

function showToast(message) {
    toast.textContent = message;
    toast.classList.remove('hidden');
    window.clearTimeout(showToast.timeout);
    showToast.timeout = window.setTimeout(() => toast.classList.add('hidden'), 3200);
}

function setLoading(isLoading) {
    predictBtn.disabled = isLoading;
    if (isLoading) {
        predictBtn.classList.add('loading');
        predictBtn.querySelector('.btn-text').classList.add('hidden');
        predictBtn.querySelector('.btn-loader').classList.remove('hidden');
    } else {
        predictBtn.classList.remove('loading');
        predictBtn.querySelector('.btn-text').classList.remove('hidden');
        predictBtn.querySelector('.btn-loader').classList.add('hidden');
    }
}

function formatNumber(value) {
    return Number(value).toLocaleString('en-IN');
}

function buildCard(college) {
    const wrapper = document.createElement('article');
    wrapper.className = 'card';
    wrapper.innerHTML = `
    <h3 class="card-title">${college.college_name}</h3>
    <div class="card-meta">
      <span>${college.city}, ${college.district}</span>
      <span>${college.college_type}</span>
    </div>
    <div class="card-row">
      <div class="card-chip">Dept Intake: ${college.dept_intake}</div>
      <div class="card-chip">Cutoff Req: ${college.cutoff_required}</div>
      <div class="card-chip">Cutoff Margin: ${college.cutoff_margin}</div>
      <div class="card-chip">Placement: ${college.placement_pct}%</div>
    </div>
    <div class="card-row" style="margin-top: 14px; gap: 10px;">
      <span class="card-chip">NIRF: ${college.nirf_rank}</span>
      <span class="card-chip">Hostel: ${college.hostel_available}</span>
      <span class="card-chip">Avg package: ₹${college.average_package}</span>
    </div>
    <div class="card-score">🔎 Score: ${college.score}</div>
  `;
    return wrapper;
}

function renderCards() {
    cardsGrid.innerHTML = '';
    let list = [...currentResults];

    if (currentFilter !== 'all') {
        list = list.filter(item => item.college_type === currentFilter);
    }

    if (currentSort === 'cutoff') {
        list.sort((a, b) => a.cutoff_required - b.cutoff_required);
    } else if (currentSort === 'placement') {
        list.sort((a, b) => b.placement_pct - a.placement_pct);
    } else if (currentSort === 'package') {
        list.sort((a, b) => b.average_package - a.average_package);
    } else {
        list.sort((a, b) => b.score - a.score);
    }

    if (!list.length) {
        emptyState.classList.remove('hidden');
        cardsGrid.classList.add('hidden');
        return;
    }

    emptyState.classList.add('hidden');
    cardsGrid.classList.remove('hidden');

    list.forEach(college => cardsGrid.appendChild(buildCard(college)));
}

async function loadMetadata() {
    try {
        const res = await fetch('/api/metadata');
        const json = await res.json();
        if (json.districts) {
            json.districts.forEach(name => {
                const option = document.createElement('option');
                option.value = name;
                option.textContent = name;
                locationSelect.appendChild(option);
            });
        }
    } catch (err) {
        console.error('Failed to load metadata', err);
        showToast('Unable to load district list. Please try again later.');
    }
}

function updateSelectedDepartment(value) {
    selectedDepartment = value;
    departmentInput.value = value;
    deptButtons.forEach(btn => btn.classList.toggle('active', btn.dataset.dept === value));
}

countPills.forEach(btn => {
    btn.addEventListener('click', () => {
        countPills.forEach(item => item.classList.remove('active'));
        btn.classList.add('active');
        topN = Number(btn.dataset.n);
        // Re-submit form with new top_n value if results are already displayed
        if (currentResults.length > 0) {
            form.dispatchEvent(new Event('submit'));
        }
    });
});

deptButtons.forEach(btn => {
    btn.addEventListener('click', () => updateSelectedDepartment(btn.dataset.dept));
});

filterChips.addEventListener('click', event => {
    const chip = event.target.closest('.filter-chip');
    if (!chip) return;
    filterChips.querySelectorAll('.filter-chip').forEach(item => item.classList.remove('active'));
    chip.classList.add('active');
    currentFilter = chip.dataset.filter;
    renderCards();
});

sortSelect.addEventListener('change', () => {
    currentSort = sortSelect.value;
    renderCards();
});

cutoffSlider.addEventListener('input', () => {
    cutoffInput.value = cutoffSlider.value;
});

cutoffInput.addEventListener('input', () => {
    cutoffSlider.value = cutoffInput.value || 0;
});

resetBtn.addEventListener('click', () => {
    resultsSection.classList.add('hidden');
    window.scrollTo({ top: 0, behavior: 'smooth' });
});

form.addEventListener('submit', async event => {
    event.preventDefault();
    if (!selectedDepartment) {
        showToast('Please choose a preferred department.');
        return;
    }
    const payload = {
        cutoff: Number(cutoffInput.value),
        community: communitySelect.value,
        department: selectedDepartment,
        location: locationSelect.value,
        top_n: topN,
    };
    if (!payload.community) {
        showToast('Select a community category.');
        return;
    }
    setLoading(true);
    try {
        const response = await fetch('/api/predict', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
        const data = await response.json();
        if (!response.ok) {
            throw new Error(data.error || 'Prediction failed');
        }
        currentResults = data.colleges;
        bannerTitle.textContent = `Found ${data.colleges.length} matching colleges`;
        bannerSub.textContent = `Cutoff: ${payload.cutoff} · Community: ${payload.community} · Department: ${payload.department}`;
        resultsSection.classList.remove('hidden');
        renderCards();
        if (!data.colleges.length) {
            showToast('No eligible colleges found for this selection.');
        }
        window.scrollTo({ top: resultsSection.offsetTop - 16, behavior: 'smooth' });
    } catch (err) {
        console.error(err);
        showToast(err.message || 'Unexpected error occurred');
    } finally {
        setLoading(false);
    }
});

window.addEventListener('DOMContentLoaded', () => {
    loadMetadata();
    cutoffInput.value = cutoffSlider.value;
    updateSelectedDepartment('CSE');
    communitySelect.value = 'OC';
});
