"""
@authors: 
 - Alycia Leonard, University of Oxford, alycia.leonard@eng.ox.ac.uk
 - Samiyha Naqvi, University of Oxford, samiyha.naqvi@eng.ox.ac.uk

Add attributes to hex file for cost of each component.
"""
import geopandas as gpd
import numpy as np
import pandas as pd

from functions import CRF

if __name__ == "__main__":
    # Load hexagons
    hexagons = gpd.read_file(snakemake.input.hexagons)

    generators = snakemake.config['generators_dict']
    plant_type = snakemake.wildcards.plant_type
    plant_parameter_dir = snakemake.params.plant_parameter_dir

    # Load necessary parameters
    demand_excel_path = snakemake.input.demand_parameters
    demand_parameters = pd.read_excel(demand_excel_path, index_col='Demand center')
    country_excel_path = snakemake.input.country_parameters
    country_parameters = pd.read_excel(country_excel_path, index_col='Country')
    country_series = country_parameters.iloc[0]
    if plant_type == "hydrogen":
        # Battery
        storage_csv_path = f'{plant_parameter_dir}/storage_units.csv'
        storage_parameters = pd.read_csv(storage_csv_path, index_col='name')
        # H2 storage
        stores_csv_path = f'{plant_parameter_dir}/stores.csv'
        stores_parameters = pd.read_csv(stores_csv_path, index_col='name')
        # Electrolyzer
        links_csv_path = f'{plant_parameter_dir}/links.csv'
        links_parameters = pd.read_csv(links_csv_path, index_col='name')
        # Generators
        generators_csv_path = f'{plant_parameter_dir}/generators.csv'
        generators_parameters = pd.read_csv(generators_csv_path, index_col='name')
    elif plant_type == "ammonia":
        # H2 storage and battery
        stores_csv_path = f'{plant_parameter_dir}/stores.csv'
        stores_parameters = pd.read_csv(stores_csv_path, index_col='name')
        # Electrolyzer
        links_csv_path = f'{plant_parameter_dir}/links.csv'
        links_parameters = pd.read_csv(links_csv_path, index_col='name')
        # Generators 
        generators_csv_path = f'{plant_parameter_dir}/generators.csv'
        generators_parameters = pd.read_csv(generators_csv_path, index_col='name')

    demand_centers = demand_parameters.index

    # For each demand center, get costs for each component
    for demand_center in demand_centers:
        print(f"\nCalculating for {demand_center} begins...")
        accounted_cost_columns = []
  
        # Store CRF from plant data
        interest_plant = country_series['Plant interest rate']
        lifetime_plant = country_series['Plant lifetime (years)']
        crf_plant = CRF(interest_plant, lifetime_plant)
        
        # Work out the cost for each component using the data for the country 
        # you are looking at
        # Battery
        if plant_type == "hydrogen":
            capital_cost_battery = storage_parameters.loc['Battery', 'capital_cost']
        elif plant_type == "ammonia":
            capital_cost_battery = stores_parameters.loc['Battery', 'capital_cost']
        hexagons[f'{demand_center} battery costs'] = \
            hexagons[f'{demand_center} battery capacity'] *\
                capital_cost_battery * crf_plant
        accounted_cost_columns.append(f'{demand_center} battery costs')
        hexagons[f'{demand_center} LC - battery costs portion'] = \
            hexagons[f'{demand_center} battery costs']/ \
                demand_parameters.loc[demand_center, 'Annual demand [kg/a]']
        
        # Electrolyzer
        capital_cost_electrolyzer = links_parameters.loc['Electrolysis', 'capital_cost']
        hexagons[f'{demand_center} electrolyzer costs'] = \
            hexagons[f'{demand_center} electrolyzer capacity'] *\
                capital_cost_electrolyzer * crf_plant
        accounted_cost_columns.append(f'{demand_center} electrolyzer costs')
        hexagons[f'{demand_center} LC - electrolyzer portion'] = \
            hexagons[f'{demand_center} electrolyzer costs']/ \
                demand_parameters.loc[demand_center, 'Annual demand [kg/a]']
        
        # H2 Storage
        if plant_type == "hydrogen":
            capital_cost_h2_storage = stores_parameters.loc['Compressed H2 Store', 'capital_cost']
        else:
            capital_cost_h2_storage = stores_parameters.loc['CompressedH2Store', 'capital_cost']
        hexagons[f'{demand_center} H2 storage costs'] = \
            hexagons[f'{demand_center} H2 storage capacity'] *\
                capital_cost_h2_storage * crf_plant
        accounted_cost_columns.append(f'{demand_center} H2 storage costs')
        hexagons[f'{demand_center} LC - H2 storage portion'] = \
            hexagons[f'{demand_center} H2 storage costs']/ \
                demand_parameters.loc[demand_center, 'Annual demand [kg/a]']

        compression_name = (
            'Hydrogen Compression'
            if plant_type == 'hydrogen'
            else 'HydrogenCompression'
        )
        compression_capex = links_parameters.loc[compression_name, 'capital_cost']
        hexagons[f'{demand_center} H2 compression costs'] = \
            hexagons[f'{demand_center} H2 compression capacity'] * \
                compression_capex * crf_plant
        accounted_cost_columns.append(f'{demand_center} H2 compression costs')
        hexagons[f'{demand_center} LC - H2 compression portion'] = \
            hexagons[f'{demand_center} H2 compression costs'] / \
                demand_parameters.loc[demand_center, 'Annual demand [kg/a]']
        
        # HB - ammonia only
        if plant_type == "ammonia":
            capital_cost_hb = links_parameters.loc['HB', 'capital_cost']
            hexagons[f'{demand_center} HB costs'] = \
                hexagons[f'{demand_center} HB capacity'] *\
                    capital_cost_hb * crf_plant
            accounted_cost_columns.append(f'{demand_center} HB costs')
            hexagons[f'{demand_center} LC - HB portion'] = \
                hexagons[f'{demand_center} HB costs']/ \
                    demand_parameters.loc[demand_center, 'Annual demand [kg/a]']

            ammonia_storage_capex = stores_parameters.loc['Ammonia', 'capital_cost']
            hexagons[f'{demand_center} NH3 storage costs'] = \
                hexagons[f'{demand_center} NH3 storage capacity'] * \
                    ammonia_storage_capex * crf_plant
            accounted_cost_columns.append(f'{demand_center} NH3 storage costs')
            hexagons[f'{demand_center} LC - NH3 storage portion'] = \
                hexagons[f'{demand_center} NH3 storage costs'] / \
                    demand_parameters.loc[demand_center, 'Annual demand [kg/a]']

            for label, capacity_suffix, link_name in (
                ('H2 withdrawal', 'H2 withdrawal capacity', 'HydrogenFromStorage'),
                ('battery discharge', 'battery discharge capacity', 'BatteryInterfaceOut'),
                ('fuel cell', 'fuel cell capacity', 'HydrogenFuelCell'),
            ):
                cost_column = f'{demand_center} {label} costs'
                hexagons[cost_column] = \
                    hexagons[f'{demand_center} {capacity_suffix}'] * \
                        links_parameters.loc[link_name, 'capital_cost'] * crf_plant
                accounted_cost_columns.append(cost_column)
                hexagons[f'{demand_center} LC - {label} portion'] = \
                    hexagons[cost_column] / \
                        demand_parameters.loc[demand_center, 'Annual demand [kg/a]']

        # Work out CRF, then work out the cost for each generator using the data 
        # for the country you are looking at
        for generator in generators:
            generator_capitalized = generator.capitalize()
            interest_generator = country_series[f'{generator_capitalized} interest rate']
            lifetime_generator = country_series[f'{generator_capitalized} lifetime (years)']
            crf_generator = CRF(interest_generator, lifetime_generator)
            capital_cost_generator = generators_parameters.loc[f'{generator_capitalized}', 'capital_cost']
            hexagons[f'{demand_center} {generator} costs'] = \
                hexagons[f'{demand_center} {generator} capacity'] * capital_cost_generator * crf_generator
            accounted_cost_columns.append(f'{demand_center} {generator} costs')
            hexagons[f'{demand_center} LC - {generator} portion'] = \
                hexagons[f'{demand_center} {generator} costs']/ \
                demand_parameters.loc[demand_center, 'Annual demand [kg/a]']

        annual_demand = demand_parameters.loc[demand_center, 'Annual demand [kg/a]']
        hexagons[f'{demand_center} accounted production costs'] = hexagons[
            accounted_cost_columns
        ].sum(axis=1, min_count=1)
        hexagons[f'{demand_center} LC - accounted production cost'] = \
            hexagons[f'{demand_center} accounted production costs'] / annual_demand
        hexagons[f'{demand_center} LC - unallocated production cost'] = \
            hexagons[f'{demand_center} production cost'] - \
                hexagons[f'{demand_center} LC - accounted production cost']
        maximum_residual = np.nanmax(
            np.abs(
                hexagons[
                    f'{demand_center} LC - unallocated production cost'
                ]
            )
        )
        if maximum_residual > 0.001:
            raise RuntimeError(
                f'Production component costs do not reconcile for '
                f'{demand_center}: maximum residual is '
                f'{maximum_residual:.6f} EUR/kg.'
            )
        hexagons[f'{demand_center} production cost reconciliation status'] = \
            'passed (absolute residual <= 0.001 EUR/kg)'
            
    print("\nCalculations complete.\n")
    hexagons.to_file(snakemake.output[0], driver='GeoJSON', encoding='utf-8')
    hexagons.to_csv(snakemake.output[1], encoding='latin-1')
