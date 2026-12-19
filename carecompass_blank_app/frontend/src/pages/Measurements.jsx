import { useEffect, useState } from "react";

const CM_PER_INCH = 2.54;
const KG_PER_POUND = 0.45359237;
const display = value => Number(value.toFixed(2)).toString();

export default function Measurements({ pregnant, initial, onSnapshot }) {
  const [units, setUnits] = useState(initial?.units || "imperial");
  const metric = units === "metric";

  // Keep each measurement in the units last edited. A toggle only changes
  // presentation, so repeated switches never compound rounding errors.
  const [height, setHeight] = useState(initial?.height || { feet: "", inches: "" });
  const [weight, setWeight] = useState(initial?.weight || { value: "", units: "imperial" });
  const fromCm = height.cm !== undefined;
  const totalInches = fromCm ? Number(height.cm) / CM_PER_INCH
    : Number(height.feet) * 12 + Number(height.inches);
  const heightCm = fromCm ? Number(height.cm) : totalInches * CM_PER_INCH;
  const validHeight = heightCm > 0 && Number.isFinite(heightCm) && (fromCm || (
    height.feet !== "" && Number.isInteger(Number(height.feet)) && Number(height.feet) >= 0 &&
    height.inches !== "" && Number(height.inches) >= 0 && Number(height.inches) < 12
  ));
  const roundedInches = Math.round(totalInches * 100);
  const feet = height.feet ?? (validHeight ? String(Math.floor(roundedInches / 1200)) : "");
  const inches = height.inches ?? (validHeight ? String((roundedInches % 1200) / 100) : "");
  const cm = height.cm ?? (validHeight ? display(heightCm) : "");

  const kg = Number(weight.value) * (weight.units === "metric" ? 1 : KG_PER_POUND);
  const validWeight = kg > 0 && Number.isFinite(kg);
  const activeWeight = weight.units === units ? Number(weight.value)
    : metric ? kg : kg / KG_PER_POUND;
  const weightText = weight.units === units ? weight.value : validWeight ? display(activeWeight) : "";
  const bmi = !pregnant && validHeight && validWeight ? kg / ((heightCm / 100) ** 2) : null;

  useEffect(() => {
    onSnapshot?.({ units, height, weight });
  }, [units, height, weight, onSnapshot]);

  return (
    <section className="measurements" aria-label="Height, weight and BMI">
      <div className="measure-header">
        <h3>Height and weight</h3>
        <div className="unit-switch" role="group" aria-label="Measurement units">
          <button type="button" aria-pressed={!metric} onClick={() => setUnits("imperial")}>
            Imperial
          </button>
          <button type="button" aria-pressed={metric} onClick={() => setUnits("metric")}>
            Metric
          </button>
        </div>
      </div>
      <input type="hidden" name="unit_system" value={units} />
      {/* Send original measurement units even if the display has been toggled. */}
      <input type="hidden" name="height_unit" value={fromCm ? "cm" : "in"} />
      <input type="hidden" name="height" value={validHeight ? (fromCm ? height.cm : totalInches) : ""} />
      <input type="hidden" name="weight_unit" value={weight.units === "metric" ? "kg" : "lb"} />
      <input type="hidden" name="weight" value={validWeight ? weight.value : ""} />
      <div className="measure-fields">
        {metric ? (
          <label>Height (cm) *
            <input type="number" inputMode="decimal" min="0.01" step="any" required
              value={cm} onChange={e => setHeight({ cm: e.target.value })} />
          </label>
        ) : (
          <div className="imperial-height">
            <label>Height (ft) *
              <input type="number" inputMode="numeric" min="0" step="1" required
                value={feet} onChange={e => setHeight({ feet: e.target.value, inches })} />
            </label>
            <label>Inches (in) *
              <input type="number" inputMode="decimal" min={feet === "0" ? "0.01" : "0"}
                max="11.999999" step="any" required
                value={inches} onChange={e => setHeight({ feet, inches: e.target.value })} />
            </label>
          </div>
        )}
        <label>Weight ({metric ? "kg" : "lb"}) *
          <input type="number" inputMode="decimal" min="0.01" step="any" required
            value={weightText} onChange={e => setWeight({ value: e.target.value, units })} />
        </label>
        <output className="bmi-readout" aria-live="polite" aria-atomic="true">
          {pregnant ? "BMI excluded during pregnancy" : (
            <>
              <span>BMI</span>
              <strong>{Number.isFinite(bmi) ? bmi.toFixed(1) : "—"}</strong>
              <span>kg/m²</span>
            </>
          )}
        </output>
      </div>
    </section>
  );
}
