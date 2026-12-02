"""
@authors:
 - Claire Halloran
 - Samiyha Naqvi, University of Oxford, samiyha.naqvi@eng.ox.ac.uk
 - Alycia Leonard, University of Oxford, alycia.leonard@eng.ox.ac.uk
 - Lukas Schirren, Imperial College London, lukas.schirren@imperial.ac.uk
Includes code from Nicholas Salmon, University of Oxford, for optimizing
the commodity's plant capacity.

Optimisation of the commodity production plant, accounting for e.g., demand 
schedule, water constraints, and renewable energy availability.
"""
import atlite
from copy import deepcopy
import geopandas as gpd
import hashlib
import json
import logging
import numpy as np
import pandas as pd
from pathlib import Path
import pyomo.environ as pm
from scipy.constants import physical_constants
import xarray as xr
import glob

from network import Network
from functions import hydrogen_mass_from_ammonia

def hydropower_potential_with_capacity(flowrate, head, capacity, eta):
    '''
    Calculate the hydropower potential considering the capacity limit.

    ...
    Parameters
    ----------
    flowrate : float
        flowrate calculated with runoff multiplied by the hydro-basin area, 
        in cubic meters per hour.
    head : float
        height difference at the hydropower site, in meters.
    capacity : float
        maximum hydropower capacity in Megawatts (MW).
    eta : float
        efficiency of the hydropower plant.

    Returns
    -------
    capacity_factor : xarray DataArray
        limited potential divided by the capacity.
    '''
    # kg/m3; Density of water
    rho = 997
    
    # m/s2; Based on the CODATA constants 2018
    g = physical_constants['standard acceleration of gravity'][0]
    
    # Transform flowrate per hour into flowrate per second
    # (if Atlite is updated to 0.4.0 the term (1000/24) can be removed)
    Q = (flowrate/(1000/24)) / 3600

    potential = (eta * rho * g * Q * head) / (1000 * 1000) # MW
    limited_potential = xr.where(potential > capacity, capacity, potential)
    capacity_factor = limited_potential / capacity

    return capacity_factor


def _snapshot_weights(network):
    weights = network.snapshot_weightings
    if isinstance(weights, pd.DataFrame):
        for column in ("objective", "generators", "stores"):
            if column in weights:
                return weights[column]
        return weights.iloc[:, 0]
    return weights


def _weighted_operation_metrics(network, generator_names):
    """Return annual utilisation and renewable curtailment diagnostics."""
    weights = _snapshot_weights(network)
    metrics = {}
    for generator in generator_names:
        name = generator.capitalize()
        capacity = float(network.generators.p_nom_opt[name])
        dispatch_series = network.generators_t.p.get(name)
        dispatch = (
            float((dispatch_series * weights).sum())
            if dispatch_series is not None
            else 0.0
        )
        available = float(
            (network.generators_t.p_max_pu[name] * weights).sum() * capacity
        )
        metrics[f"{generator}_capacity_factor"] = (
            dispatch / (capacity * 8760) if capacity > 0 else 0.0
        )
        metrics[f"{generator}_curtailment_fraction"] = (
            max(0.0, 1 - dispatch / available) if available > 0 else 0.0
        )

    electrolyser_capacity = float(network.links.p_nom_opt["Electrolysis"])
    electrolyser_input = float(
        (network.links_t.p0["Electrolysis"] * weights).sum()
    )
    metrics["electrolyser_capacity_factor"] = (
        electrolyser_input / (electrolyser_capacity * 8760)
        if electrolyser_capacity > 0
        else 0.0
    )
    return metrics


def _solve_result_parts(solve_result):
    return (
        tuple(map(str, solve_result))
        if isinstance(solve_result, (tuple, list))
        else (str(solve_result),)
    )


def _is_infeasible_solve(solve_result):
    normalized = (part.lower() for part in _solve_result_parts(solve_result))
    return any(
        "infeasible" in part or "unbounded" in part
        for part in normalized
    )


def _require_successful_solve(solve_result):
    parts = _solve_result_parts(solve_result)
    normalized = {part.lower() for part in parts}
    if not ({"ok", "optimal"} & normalized):
        raise RuntimeError(f"Plant optimisation did not succeed: {parts}")
    return ":".join(parts)


def _active_extendable_capacity_bounds(network, tolerance=0.999):
    """Return finite extendable-capacity ceilings reached by a solved network."""
    active = []
    component_specs = (
        ("Generator", network.generators, "p_nom_opt", "p_nom_max"),
        ("Link", network.links, "p_nom_opt", "p_nom_max"),
        ("Store", network.stores, "e_nom_opt", "e_nom_max"),
        ("StorageUnit", network.storage_units, "p_nom_opt", "p_nom_max"),
    )
    for component, table, optimum_column, maximum_column in component_specs:
        if optimum_column not in table or maximum_column not in table:
            continue
        for name, row in table.iterrows():
            if "capital_cost" in table and row["capital_cost"] <= 0:
                continue
            optimum = row[optimum_column]
            maximum = row[maximum_column]
            if (
                pd.notna(optimum)
                and pd.notna(maximum)
                and np.isfinite(maximum)
                and maximum > 0
                and optimum >= tolerance * maximum
            ):
                active.append(f"{component}:{name}")
    return active

def _nh3_pyomo_constraints(n, snapshots):
    """Includes a series of additional constraints which make the ammonia plant work as needed:
    i) Battery sizing
    ii) Ramp hard constraints down (Cannot be violated)
    iii) Ramp hard constraints up (Cannot be violated)
    iv) Ramp soft constraints down
    v) Ramp soft constraints up
    (iv) and (v) just softly suppress ramping so that the model doesn't 'zig-zag', which looks a bit odd on operation.
    Makes very little difference on LCOA. """
    timestep = int(snakemake.config['freq'].split('H')[0])
    # The battery constraint is built here - it doesn't need a special function because it doesn't depend on time
    n.model.battery_interface = pm.Constraint(
        rule=lambda model: n.model.link_p_nom['BatteryInterfaceIn'] ==
                        n.model.link_p_nom['BatteryInterfaceOut'] /
                        n.links.efficiency["BatteryInterfaceOut"])

    # Constrain the maximum discharge of the H2 storage relative to its size
    time_step_cycle = 4/8760*timestep*0.5  # Factor 0.5 for 3 hour time step, 0.5 for oversized storage
    n.model.cycling_limit = pm.Constraint(
        rule=lambda model: n.model.link_p_nom['BatteryInterfaceOut'] ==
                        n.model.store_e_nom['CompressedH2Store'] * time_step_cycle)

    # The HB Ramp constraints are functions of time, so we need to create some pyomo sets/parameters to represent them.
    n.model.t = pm.Set(initialize=n.snapshots)
    n.model.HB_max_ramp_down = pm.Param(initialize=n.links.loc['HB'].ramp_limit_down)
    n.model.HB_max_ramp_up = pm.Param(initialize=n.links.loc['HB'].ramp_limit_up)

    # Using those sets/parameters, we can now implement the constraints...
    logging.warning('Pypsa has been overridden - Ramp rates on NH3 plant are included')
    n.model.NH3_pyomo_overwrite_ramp_down = pm.Constraint(n.model.t, rule=_nh3_ramp_down)
    n.model.NH3_pyomo_overwrite_ramp_up = pm.Constraint(n.model.t, rule=_nh3_ramp_up)
    # n.model.NH3_pyomo_penalise_ramp_down = pm.Constraint(n.model.t, rule=_penalise_ramp_down)
    # n.model.NH3_pyomo_penalise_ramp_up = pm.Constraint(n.model.t, rule=_penalise_ramp_up)

def _nh3_ramp_down(model, t):
    """Places a cap on how quickly the ammonia plant can ramp down"""
    timestep = int(snakemake.config['freq'].split('H')[0])
    if t == model.t.at(1):

        old_rate = model.link_p['HB', model.t.at(-1)]
    else:
        # old_rate = model.link_p['HB', t - 1]
        old_rate = model.link_p['HB', t - pd.Timedelta(timestep, unit = 'H')]

    return old_rate - model.link_p['HB', t] <= \
        model.link_p_nom['HB'] * model.HB_max_ramp_down
    # Note 20 is the UB of the size of the ammonia plant; essentially if x = 0 then the constraint is not active


def _nh3_ramp_up(model, t):
    """Places a cap on how quickly the ammonia plant can ramp down"""
    timestep = int(snakemake.config['freq'].split('H')[0])
    if t == model.t.at(1):
        old_rate = model.link_p['HB', model.t.at(-1)]
    else:
        # old_rate = model.link_p['HB', t - 1]
        old_rate = model.link_p['HB', t - pd.Timedelta(timestep, unit = 'H')]


    return model.link_p['HB', t] - old_rate <= \
        model.link_p_nom['HB'] * model.HB_max_ramp_up()

if __name__ == "__main__":
    country_params_filepath = snakemake.input.country_parameters
    demand_params_filepath = snakemake.input.demand_parameters
    country_params = pd.read_excel(country_params_filepath, index_col='Country')
    country_series = country_params.iloc[0]
    demand_params = pd.read_excel(demand_params_filepath, index_col='Demand center')
    all_demand_centers = demand_params.index
    reuse_homogeneous_demand = snakemake.config.get(
        'plant_optimization', {}
    ).get('reuse_homogeneous_demand', False)
    reference_demand_center = demand_params['Annual demand [kg/a]'].astype(float).idxmax()
    demand_centers = list(all_demand_centers)
    if reuse_homogeneous_demand:
        demand_centers = [reference_demand_center] + [
            center for center in demand_centers
            if center != reference_demand_center
        ]

    years = snakemake.config["years_to_check"]
    weather_year = int(snakemake.wildcards.weather_year)
    end_weather_year = weather_year + years
    start_date = f'{weather_year}-01-01'
    end_date = f'{end_weather_year}-01-01'
    solver = snakemake.config['solver']
    solver_options = snakemake.config.get(
        'solver_options',
        {'LogToConsole': 0, 'OutputFlag': 0},
    )
    generators = snakemake.config['generators_dict']
    hexagons = gpd.read_file(snakemake.input.hexagons)
    batch_index = int(snakemake.params.batch_index)
    batch_count = int(snakemake.params.batch_count)
    if not 0 <= batch_index < batch_count:
        raise ValueError(
            f'Invalid plant batch {batch_index}; expected 0 <= batch < {batch_count}'
        )
    total_hexagon_count = len(hexagons)
    profile_indices = np.arange(total_hexagon_count)[batch_index::batch_count]
    hexagons = hexagons.iloc[profile_indices].copy().reset_index(drop=True)

    # Get a uniform capacity layout for all grid cells. https://atlite.readthedocs.io/en/master/ref_api.html
    renewable_profiles = xr.open_dataset(snakemake.input.renewable_profiles)
    if int(renewable_profiles.attrs.get('hexagon_count', -1)) != total_hexagon_count:
        raise ValueError(
            'Cached renewable profiles do not match the configured hexagon set'
        )
    cutout = None
    layout = None
    if 'hydro' in generators:
        cutout_filepath = (
            f'cutouts/{snakemake.wildcards.country}_'
            f'{snakemake.wildcards.weather_year}.nc'
        )
        cutout = atlite.Cutout(cutout_filepath)
        layout = cutout.uniform_layout()
    profiles = []
    len_hexagons = len(hexagons)
    has_water_limit = snakemake.config['water']['has_limit']
    water_limit_amount = snakemake.config['water']['annual_limit']
    freq = snakemake.config['freq']
    plant_type = snakemake.wildcards.plant_type
    plant_parameter_dir = snakemake.params.plant_parameter_dir
    active_capacity_bounds = []
    bounded_hexagon_indices = set()
    scaling_source_centers = np.full(
        len_hexagons, reference_demand_center, dtype=object
    )
    completed_demand_centers = set()

    output_path = Path(str(snakemake.output[0]))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    progress_path = output_path.with_suffix('.progress.geojson')
    progress_state_path = output_path.with_suffix('.progress.json')
    model_source_paths = [
        Path('src/main/plant_optimization.py'),
        Path('src/main/network.py'),
        Path('src/main/functions.py'),
    ]
    checkpoint_signature = {
        'model_source_sha256': {
            str(path): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in model_source_paths
        },
        'finance_scenario': snakemake.wildcards.finance_scenario,
        'substitution': snakemake.wildcards.substitution,
        'technology_case': snakemake.wildcards.technology_case,
        'plant_type': plant_type,
        'weather_year': str(snakemake.wildcards.weather_year),
        'solver': solver,
        'solver_options': solver_options,
        'input_stats': {
            str(path): [Path(path).stat().st_size, Path(path).stat().st_mtime_ns]
            for path in snakemake.input
        },
    }
    if progress_path.exists() and progress_state_path.exists():
        progress_state = json.loads(progress_state_path.read_text())
        if progress_state.get('signature') == checkpoint_signature:
            progress_hexagons = gpd.read_file(progress_path)
            if (
                len(progress_hexagons) != len_hexagons
                or not progress_hexagons['h3_index'].equals(hexagons['h3_index'])
            ):
                raise ValueError('Plant checkpoint does not match batch H3 rows')
            hexagons = progress_hexagons
            completed_demand_centers = set(
                progress_state['completed_demand_centers']
            )
            bounded_hexagon_indices = set(
                progress_state['bounded_hexagon_indices']
            )
            scaling_source_centers = np.asarray(
                progress_state['scaling_source_centers'], dtype=object
            )
            print(
                f"Resuming batch {batch_index} after completed demand centres: "
                f"{sorted(completed_demand_centers)}"
            )
        else:
            print(f"Ignoring stale checkpoint for batch {batch_index}")
    
    # Creating hydropower generator profile
    if "hydro" in generators:
        print("Creating hydropower profile for network")
        location_hydro = gpd.read_file(f'data/{snakemake.wildcards.country}/hydro/{snakemake.wildcards.country}_hydropower_dams.gpkg')
        location_hydro['lat'] = location_hydro.geometry.y
        location_hydro['lon'] = location_hydro.geometry.x
        hydrobasins = gpd.read_file(glob.glob(f'data/{snakemake.wildcards.country}/hydro/*.shp')[0])
        
        runoff = cutout.hydro(
            plants=location_hydro,
            hydrobasins= hydrobasins,
            # Normalize output per unit area
            per_unit=True
            ).resample(time=freq).mean()
        
        # Efficiency of hydropower plant
        eta = snakemake.config['efficiency']['hydro']

        capacity_factor = xr.apply_ufunc(
            hydropower_potential_with_capacity,
            runoff,
            xr.DataArray(location_hydro['head'].values, dims=['plant']),
            xr.DataArray(location_hydro['capacity'].values, dims=['plant']),
            eta,
            vectorize=True,
            # Dask for parallel computation
            dask='parallelized',
            output_dtypes=[float]
            )

        hydro_hex_mapping = gpd.sjoin(location_hydro, hexagons, how='left', 
                                      predicate='within')
        num_time_steps = len(capacity_factor.time)

        hydro_profile = xr.DataArray(
            data=np.zeros((len_hexagons, num_time_steps)),
            dims=['hexagon', 'time'],
            coords={'hexagon': np.arange(len_hexagons), 
                    'time': capacity_factor.time}
            )

        for hex_index in range(len_hexagons):
            plants_in_hex = hydro_hex_mapping[hydro_hex_mapping['index_right'] == hex_index].index.tolist()
            if len(plants_in_hex) > 0:
                hex_capacity_factor = capacity_factor.sel(plant=plants_in_hex)
                plant_capacities = xr.DataArray(location_hydro.loc[plants_in_hex]['capacity'].values, dims=['plant'])

                weights = plant_capacities / plant_capacities.sum()
                weighted_avg_capacity_factor = (hex_capacity_factor * weights).sum(dim='plant')
                hydro_profile.loc[hex_index] = weighted_avg_capacity_factor

    # Creating geothermal generator profile
    if "geothermal" in generators:
        print("Creating geothermal profile for network")
        geo_locations = gpd.read_file(f'data/{snakemake.wildcards.country}/geothermal/{snakemake.wildcards.country}_geothermal_plants.gpkg')
        geo_hex_mapping = gpd.sjoin(geo_locations, hexagons, how='left', 
                                      predicate='within')
        
        geothermal_profile = xr.DataArray(
            data=np.zeros((len_hexagons)),
            dims=['hexagon'],
            coords={'hexagon': np.arange(len_hexagons)}
            )
        
        for hex_index in range(len_hexagons):
            plants_in_hex = geo_hex_mapping[geo_hex_mapping['index_right'] == hex_index].index.tolist()
            if len(plants_in_hex) > 0:
                hex_capacity_factor = snakemake.config['efficiency']['geothermal']
                plant_capacities = xr.DataArray(geo_locations.loc[plants_in_hex]['capacity'].values, dims=['plant'])

                weights = plant_capacities / plant_capacities.sum()
                weighted_avg_capacity_factor = (hex_capacity_factor * weights).sum(dim='plant')
                geothermal_profile.loc[hex_index] = weighted_avg_capacity_factor
    
    # Creating solar generator profile
    if "solar" in generators:
        solar_profile = renewable_profiles['solar'].isel(
            hexagon=profile_indices
        ).assign_coords(hexagon=np.arange(len_hexagons))
    
    # Creating wind generator profile
    if "wind" in generators:
        wind_profile = renewable_profiles['wind'].isel(
            hexagon=profile_indices
        ).assign_coords(hexagon=np.arange(len_hexagons))

    # Adding generators into profiles list
    for gen in generators:
        # profile = f'{gen}_profile'
        if gen == 'solar':
            profiles.append(solar_profile)
        elif gen == 'wind':
            profiles.append(wind_profile)
        elif gen == 'hydro':
            profiles.append(hydro_profile)
        elif gen == 'geothermal':
            profiles.append(geothermal_profile)

    # Loop through all demand centers
    for demand_center in demand_centers:
        if demand_center in completed_demand_centers:
            continue
        print(f"\nOptimisation for {demand_center} begins...")
        # Store results
        lcs = np.zeros(len_hexagons)
        generators_capacities = deepcopy(snakemake.config['generators_dict'])
        electrolyzer_capacities= np.zeros(len_hexagons)
        battery_capacities = np.zeros(len_hexagons)
        h2_storages= np.zeros(len_hexagons)
        h2_compression_capacities = np.zeros(len_hexagons)
        electrolyser_capacity_factors = np.zeros(len_hexagons)
        solver_statuses = np.empty(len_hexagons, dtype=object)
        production_result_statuses = np.empty(len_hexagons, dtype=object)
        production_basis_sources = np.empty(len_hexagons, dtype=object)
        renewable_capacity_factors = {
            gen: np.zeros(len_hexagons) for gen in generators_capacities
        }
        renewable_curtailment = {
            gen: np.zeros(len_hexagons) for gen in generators_capacities
        }

        # Ammonia extra storage variables
        if plant_type == "ammonia":
            nh3_storages = np.zeros(len_hexagons)
            hb_capacities = np.zeros(len_hexagons)
            h2_withdrawal_capacities = np.zeros(len_hexagons)
            battery_discharge_capacities = np.zeros(len_hexagons)
            fuel_cell_capacities = np.zeros(len_hexagons)

        annual_demand_quantity = float(demand_params.loc[demand_center,'Annual demand [kg/a]'])
        total_demand = annual_demand_quantity*years
        is_reuse_target = (
            reuse_homogeneous_demand
            and demand_center != reference_demand_center
        )
        next_bounded_hexagon_indices = set()

        # Loop through all hexagons
        for i in range(len_hexagons):
            source_center = scaling_source_centers[i]
            # A row solved here is its own production basis. Only rows reused
            # from another demand centre's solution record that centre.
            production_basis_sources[i] = demand_center
            if is_reuse_target and i not in bounded_hexagon_indices:
                production_basis_sources[i] = source_center
                source_demand = float(
                    demand_params.loc[source_center, 'Annual demand [kg/a]']
                )
                demand_ratio = annual_demand_quantity / source_demand
                for gen in generators_capacities:
                    generators_capacities[gen].append(
                        hexagons.loc[
                            i, f'{source_center} {gen} capacity'
                        ] * demand_ratio
                    )
                    renewable_capacity_factors[gen][i] = hexagons.loc[
                        i, f'{source_center} {gen} capacity factor'
                    ]
                    renewable_curtailment[gen][i] = hexagons.loc[
                        i, f'{source_center} {gen} curtailment fraction'
                    ]
                lcs[i] = hexagons.loc[
                    i, f'{source_center} production cost'
                ]
                electrolyzer_capacities[i] = hexagons.loc[
                    i, f'{source_center} electrolyzer capacity'
                ] * demand_ratio
                battery_capacities[i] = hexagons.loc[
                    i, f'{source_center} battery capacity'
                ] * demand_ratio
                h2_storages[i] = hexagons.loc[
                    i, f'{source_center} H2 storage capacity'
                ] * demand_ratio
                h2_compression_capacities[i] = hexagons.loc[
                    i, f'{source_center} H2 compression capacity'
                ] * demand_ratio
                electrolyser_capacity_factors[i] = hexagons.loc[
                    i, f'{source_center} electrolyzer capacity factor'
                ]
                solver_statuses[i] = hexagons.loc[
                    i, f'{source_center} solver status'
                ]
                production_result_statuses[i] = 'analytically scaled'
                if plant_type == 'ammonia':
                    for values, suffix in (
                        (nh3_storages, 'NH3 storage capacity'),
                        (hb_capacities, 'HB capacity'),
                        (h2_withdrawal_capacities, 'H2 withdrawal capacity'),
                        (battery_discharge_capacities, 'battery discharge capacity'),
                        (fuel_cell_capacities, 'fuel cell capacity'),
                    ):
                        values[i] = hexagons.loc[
                            i, f'{source_center} {suffix}'
                        ] * demand_ratio
                continue

            print(f"\nCurrently optimising {i+1} of {len_hexagons} hexagons...")
            gen_index = 0
            generators = deepcopy(snakemake.config['generators_dict'])
            
            # Creating demand schedule
            demand_schedule_index = pd.date_range(start_date, end_date, freq = "1H", inclusive='left')
            freq_demand_quantity = total_demand/demand_schedule_index.size
            demand_schedule = pd.DataFrame(freq_demand_quantity, index=demand_schedule_index, columns=['Demand'])
            demand_resampled_schedule = demand_schedule.resample(freq).mean()
            
            # Collecting information that is needed for Network set up.
            for gen in generators:
                potential = profiles[gen_index].sel(hexagon=i)

                gen_capacity = snakemake.config['gen_capacity'][gen]
                if gen == "wind":
                    max_capacity = hexagons.loc[i,'theo_turbines']*gen_capacity
                elif gen == "solar":
                    max_capacity = hexagons.loc[i,'theo_pv']*gen_capacity
                # -- Need to change solar and wind names in data-prep to have the below only
                else:
                    max_capacity = hexagons.loc[i,gen]*gen_capacity

                generators[gen].append(potential)
                generators[gen].append(max_capacity)
                gen_index += 1

            # Check for water constraint before any solving occurs
            if has_water_limit == True:
                if plant_type == "hydrogen":
                    # Check if hydrogen demand can be met based on water 
                    # availability kg H2 per cubic meter of water
                    water_constraint =  annual_demand_quantity > water_limit_amount * 111.57
                elif plant_type == "ammonia":
                    # Convert ammonia output to its stoichiometric H2 content.
                    total_hydrogen_demand = hydrogen_mass_from_ammonia(
                        annual_demand_quantity
                    )
                    # Check if hydrogen demand can be met based on water 
                    # availability kg H2 per cubic meter of water
                    water_constraint = total_hydrogen_demand > water_limit_amount * 111.57
                    
                # Note: this constraint is purely stoichiometric
                # - more water may be needed for cooling or other processes
                if water_constraint == True:
                    print('Not enough water to meet demand!')
                    lcs[i] = np.nan
                    electrolyzer_capacities[i] = np.nan
                    battery_capacities[i] = np.nan
                    h2_storages[i] = np.nan
                    h2_compression_capacities[i] = np.nan
                    electrolyser_capacity_factors[i] = np.nan
                    solver_statuses[i] = "water_infeasible"
                    production_result_statuses[i] = 'infeasible'
                    scaling_source_centers[i] = demand_center
                    next_bounded_hexagon_indices.add(i)
                    for gen in generators:
                        generators_capacities[gen].append(np.nan)
                        renewable_capacity_factors[gen][i] = np.nan
                        renewable_curtailment[gen][i] = np.nan
                    if plant_type == "ammonia": 
                        nh3_storages[i] = np.nan
                        hb_capacities[i] = np.nan
                        h2_withdrawal_capacities[i] = np.nan
                        battery_discharge_capacities[i] = np.nan
                        fuel_cell_capacities[i] = np.nan
                    continue
            
            # Set up the network
            network_class = Network(
                plant_type,
                generators,
                plant_parameter_dir=plant_parameter_dir,
            )
            network_class.set_network(demand_resampled_schedule, country_series)
            network_class.set_generators_in_network(country_series)

            if plant_type == "hydrogen":
                # Solve
                solve_result = network_class.n.lopf(solver_name=solver,
                    solver_options=solver_options,
                    pyomo=False,
                    )
                
            elif plant_type == "ammonia":
                # Solve 
                solve_result = network_class.n.lopf(solver_name=solver,
                    solver_options=solver_options,
                    pyomo=True,
                    extra_functionality=_nh3_pyomo_constraints)

            if _is_infeasible_solve(solve_result):
                lcs[i] = np.nan
                electrolyzer_capacities[i] = np.nan
                battery_capacities[i] = np.nan
                h2_storages[i] = np.nan
                h2_compression_capacities[i] = np.nan
                electrolyser_capacity_factors[i] = np.nan
                solver_statuses[i] = ":".join(_solve_result_parts(solve_result))
                production_result_statuses[i] = "infeasible"
                scaling_source_centers[i] = demand_center
                next_bounded_hexagon_indices.add(i)
                for gen in generators:
                    generators_capacities[gen].append(np.nan)
                    renewable_capacity_factors[gen][i] = np.nan
                    renewable_curtailment[gen][i] = np.nan
                if plant_type == "ammonia":
                    nh3_storages[i] = np.nan
                    hb_capacities[i] = np.nan
                    h2_withdrawal_capacities[i] = np.nan
                    battery_discharge_capacities[i] = np.nan
                    fuel_cell_capacities[i] = np.nan
                continue

            solver_statuses[i] = _require_successful_solve(solve_result)
            if plant_type == "hydrogen":
                h2_storages[i] = network_class.n.stores.e_nom_opt['Compressed H2 Store']
                h2_compression_capacities[i] = network_class.n.links.p_nom_opt[
                    'Hydrogen Compression'
                ]
                battery_capacities[i] = network_class.n.storage_units.p_nom_opt['Battery']
            elif plant_type == "ammonia":
                h2_storages[i] = network_class.n.stores.e_nom_opt['CompressedH2Store']
                h2_compression_capacities[i] = network_class.n.links.p_nom_opt[
                    'HydrogenCompression'
                ]
                # !!! need to save ammonia storage capacity as well
                nh3_storages[i] = network_class.n.stores.e_nom_opt['Ammonia']
                hb_capacities[i] = network_class.n.links.p_nom_opt['HB']
                battery_capacities[i] = network_class.n.stores.e_nom_opt['Battery']
                h2_withdrawal_capacities[i] = network_class.n.links.p_nom_opt[
                    'HydrogenFromStorage'
                ]
                battery_discharge_capacities[i] = network_class.n.links.p_nom_opt[
                    'BatteryInterfaceOut'
                ]
                fuel_cell_capacities[i] = network_class.n.links.p_nom_opt[
                    'HydrogenFuelCell'
                ]

            lcs[i] = network_class.n.objective/total_demand
            production_result_statuses[i] = 'simulated'
            scaling_source_centers[i] = demand_center
            electrolyzer_capacities[i] = network_class.n.links.p_nom_opt['Electrolysis']
            operation_metrics = _weighted_operation_metrics(
                network_class.n, generators.keys()
            )
            electrolyser_capacity_factors[i] = operation_metrics[
                "electrolyser_capacity_factor"
            ]

            for gen in generators:
                generators_capacities[gen].append(network_class.n.generators.p_nom_opt[gen.capitalize()])
                renewable_capacity_factors[gen][i] = operation_metrics[
                    f"{gen}_capacity_factor"
                ]
                renewable_curtailment[gen][i] = operation_metrics[
                    f"{gen}_curtailment_fraction"
                ]
            active_bounds = _active_extendable_capacity_bounds(network_class.n)
            if active_bounds:
                next_bounded_hexagon_indices.add(i)
                for bound in active_bounds:
                    active_capacity_bounds.append(
                        f"demand_center={demand_center}, batch={batch_index}, "
                        f"hexagon={i}, h3_index={hexagons.loc[i, 'h3_index']}, "
                        f"{bound}"
                    )
        
        print("\nOptimisation complete.\n")        
        # Updating results in hexagon file
        for gen, capacities in generators_capacities.items():
            hexagons[f'{demand_center} {gen} capacity'] = capacities
            hexagons[f'{demand_center} {gen} capacity factor'] = renewable_capacity_factors[gen]
            hexagons[f'{demand_center} {gen} curtailment fraction'] = renewable_curtailment[gen]
        hexagons[f'{demand_center} electrolyzer capacity'] = electrolyzer_capacities
        hexagons[f'{demand_center} electrolyzer capacity factor'] = electrolyser_capacity_factors
        hexagons[f'{demand_center} solver status'] = solver_statuses
        hexagons[f'{demand_center} production result status'] = production_result_statuses
        hexagons[f'{demand_center} production basis source'] = production_basis_sources
        hexagons[f'{demand_center} battery capacity'] = battery_capacities
        hexagons[f'{demand_center} H2 storage capacity'] = h2_storages
        hexagons[f'{demand_center} H2 compression capacity'] = h2_compression_capacities
        hexagons[f'{demand_center} production cost'] = lcs
        if plant_type == "ammonia":        
            hexagons[f'{demand_center} NH3 storage capacity'] = nh3_storages
            hexagons[f'{demand_center} HB capacity'] = hb_capacities
            hexagons[f'{demand_center} H2 withdrawal capacity'] = h2_withdrawal_capacities
            hexagons[f'{demand_center} battery discharge capacity'] = battery_discharge_capacities
            hexagons[f'{demand_center} fuel cell capacity'] = fuel_cell_capacities
        bounded_hexagon_indices = next_bounded_hexagon_indices
        print(
            f"{demand_center}: {len(bounded_hexagon_indices)} of "
            f"{len_hexagons} solved rows remain capacity-bound."
        )
        completed_demand_centers.add(demand_center)
        hexagons.to_file(progress_path, driver='GeoJSON', encoding='utf-8')
        progress_state_path.write_text(json.dumps({
            'signature': checkpoint_signature,
            'completed_demand_centers': list(completed_demand_centers),
            'bounded_hexagon_indices': sorted(bounded_hexagon_indices),
            'scaling_source_centers': scaling_source_centers.tolist(),
        }, indent=2))

    if reuse_homogeneous_demand:
        print(
            f"Batch {batch_index}: cascading row-level reuse complete; "
            "each smaller demand was explicitly solved only where its "
            "recorded basis solution reached a finite capacity bound."
        )

    hexagons.to_file(output_path, driver='GeoJSON', encoding='utf-8')
    progress_path.unlink(missing_ok=True)
    progress_state_path.unlink(missing_ok=True)
