const form = document.getElementById("predict-form");
const cityByState = {
  "Chandigarh": ["Chandigarh"], "Delhi": ["Delhi"], "Gujarat": ["Ahmedabad"],
  "Karnataka": ["Bangalore"], "Maharashtra": ["Mumbai", "Pune"], "Rajasthan": ["Jaipur"],
  "Tamil Nadu": ["Chennai"], "Telangana": ["Hyderabad"], "West Bengal": ["Kolkata"]
};
const stateSelect = document.getElementById("state-select");
const citySelect = document.getElementById("city-select");
if (stateSelect && citySelect) {
  stateSelect.addEventListener("change", () => {
    citySelect.replaceChildren(new Option("Choose city", ""));
    for (const city of (cityByState[stateSelect.value] || [])) citySelect.add(new Option(city, city));
  });
}
if (form) {
  const button = document.getElementById("submit-btn");
  const errorBox = document.getElementById("error");
  const resultMessage = document.getElementById("result-message");
  const priceBox = document.getElementById("price");
  const currencyNote = document.getElementById("currency-note");
  const modelName = document.getElementById("model-name");
  const r2Score = document.getElementById("r2-score");
  const numericKeys = ["BHK", "Bathrooms", "Super_Area_SqFt", "Carpet_Area_SqFt", "Floor_Number", "Total_Floors", "Age_of_Property", "Parking", "Lift_Available", "Gated_Community", "Distance_to_Metro_km", "Distance_to_City_Center_km"];
  form.addEventListener("submit", async (event) => {
    event.preventDefault(); errorBox.textContent = ""; button.disabled = true;
    button.innerHTML = '<span>Calculating estimate…</span><span class="btn-arrow">◌</span>';
    const payload = Object.fromEntries(new FormData(form).entries());
    for (const key of numericKeys) payload[key] = Number(payload[key]);
    try {
      const response = await fetch("/api/predict", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(payload)});
      const data = await response.json();
      if (response.status === 401 && data.login_required) { window.location.href = "/"; return; }
      if (!response.ok) throw new Error(data.error || "Prediction request failed.");
      resultMessage.hidden = true; priceBox.hidden = false; priceBox.textContent = data.predicted_price_lakhs >= 100 ? `₹${(data.predicted_price_lakhs / 100).toFixed(2)} Crore` : data.formatted_price;
      currencyNote.textContent = data.currency_note || ""; modelName.textContent = data.model || "Trained model";
      r2Score.textContent = data.test_metrics ? Number(data.test_metrics.R2).toFixed(3) : "—";
    } catch (error) { errorBox.textContent = error.message || "Something went wrong."; }
    finally { button.disabled = false; button.innerHTML = '<span>Generate estimate</span><span class="btn-arrow">↗</span>'; }
  });
}
const logoutButton = document.getElementById("logout-btn");
if (logoutButton) logoutButton.addEventListener("click", async () => {
  logoutButton.disabled = true;
  try { await fetch("/api/auth/logout", {method:"POST"}); } finally { window.location.href = "/"; }
});
