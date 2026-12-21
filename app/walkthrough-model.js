/* Browser copies of the formulas in model/scenario_model.py and model/feasibility_data.py,
   used by the Methodology walkthrough. model/tests/test_walkthrough.py checks they agree.
   No DOM access here, so the tests can import this file in Node. */

const rampedYears = (horizon, rampYears, rampShare) => {
  const ramp = Math.min(rampYears, horizon);
  return horizon - ramp + ramp * rampShare;
};

export function aduAdditional(county, a) {
  const eligible = (county.sfDetached + county.sfAttached) * county.aduLotShare;
  return eligible * a.adu_uptake_per_year * county.aduMarketFactor
    * rampedYears(a.horizon_years, a.adu_ramp_years, a.adu_ramp_share) * a.net_homes_per_permit;
}

export function middleAdditional(county, a) {
  const perYear = (county.sfAttached * a.missing_middle_effect_per_1k_per_year * a.missing_middle_net_units_per_conversion
    + county.sfDetached * a.missing_middle_detached_sites_per_1k_per_year * a.missing_middle_detached_net_units_per_site) / 1000;
  const eligible = county.middleEligibleShare ?? a.missing_middle_eligible_share;
  const factor = Math.max(Math.min(county.middleMarketFactor, a.missing_middle_market_factor_cap), 0);
  return perYear * eligible * factor
    * rampedYears(a.horizon_years, a.missing_middle_ramp_years, a.missing_middle_ramp_share);
}

export function feesAdditional(county, a) {
  const saving = a.pa_fee_per_unit * a.development_fee_reduction * a.fee_pass_through;
  return county.baseline * a.fee_supply_elasticity * saving / county.feeCostPerUnit * a.net_homes_per_permit;
}

export const statewide = (records, formula, a) =>
  records.reduce((sum, county) => sum + Math.round(formula(county, a)), 0);

/* One building type on one county's representative site. `p` holds the feasibility
   inputs plus fee_per_unit; `feeCut` is the share of the fee removed. */
export function proforma(county, name, type, p, feeCut = 0) {
  const adu = name === 'ADU';
  const premium = {IRC: 0, IBC: p.ibc_premium, ADU: p.adu_premium}[type.code];
  const {units, sqft} = type;
  const hard = p.hard_cost_psf * (p.use_county_index ? county.costIndex : 1) * (1 + premium) * sqft * units;
  const soft = hard * p.soft_share;
  const fees = p.fee_per_unit * (1 - feeCut) * (adu ? p.adu_fee_share : 1) * units;
  const land = adu ? 0 : p.site === 'teardown' ? county.medianHomeValue + p.demo_cost : county.medianHomeValue * p.land_share;
  const rent = county.medianGrossRent * p.rent_premium * (sqft / p.ref_rent_sqft) ** p.rent_size_elasticity;
  const rentValue = rent * 12 * (1 - p.opex_share) / p.cap_rate * units;
  const saleValue = county.medianHomeValue / p.ref_home_sqft * p.sale_premium * sqft * units;
  const exit = adu ? 'rent' : p.exit === 'typical' ? type.exit : p.exit;
  const value = exit === 'rent' ? rentValue : exit === 'sale' ? saleValue : Math.max(rentValue, saleValue);
  const totalCost = hard + soft + fees + land;
  const margin = value / totalCost - 1;
  const status = margin >= p.profit ? 'viable' : margin >= p.profit - p.marginal_band ? 'marginal' : 'infeasible';
  return {units, hard, soft, fees, land, value, totalCost, margin, status};
}
