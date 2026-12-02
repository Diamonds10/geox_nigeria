"""
@authors:
 - Claire Halloran
 - Samiyha Naqvi, University of Oxford, samiyha.naqvi@eng.ox.ac.uk
 - Alycia Leonard, University of Oxford, alycia.leonard@eng.ox.ac.uk

Bring together all previous data to calculate lowest-cost of commodity.
"""
import geopandas as gpd
import pandas as pd

from utils import check_folder_exists

def main():
    plant_hexagons = gpd.read_file(snakemake.input.plant_hexagons)
    hexagons = gpd.read_file(snakemake.input.transport_hexagons)
    if len(plant_hexagons) != len(hexagons):
        raise ValueError("Plant and transport hexagon files have different lengths")
    if 'h3_index' in hexagons and not hexagons['h3_index'].equals(
        plant_hexagons['h3_index']
    ):
        raise ValueError("Plant and transport hexagon files are not identically ordered")
    demand_params_filepath = snakemake.input.demand_parameters
    demand_center_list = pd.read_excel(demand_params_filepath,
                                    index_col='Demand center')
    demand_centers = demand_center_list.index
    plant_type = snakemake.wildcards.plant_type

    for column in ('Ocean water costs', 'Freshwater costs', 'Lowest water cost',
                   'Selected water source mode'):
        hexagons[column] = plant_hexagons[column]

    scalable_suffixes = [
        'solar capacity',
        'wind capacity',
        'electrolyzer capacity',
        'battery capacity',
        'H2 storage capacity',
        'H2 compression capacity',
    ]
    if plant_type == 'ammonia':
        scalable_suffixes.extend([
            'NH3 storage capacity',
            'HB capacity',
            'H2 withdrawal capacity',
            'battery discharge capacity',
            'fuel cell capacity',
        ])
    invariant_suffixes = [
        'production cost',
        'solar capacity factor',
        'wind capacity factor',
        'solar curtailment fraction',
        'wind curtailment fraction',
        'electrolyzer capacity factor',
        'solver status',
    ]
    for demand_center in demand_centers:
        for suffix in scalable_suffixes:
            column = f'{demand_center} {suffix}'
            hexagons[column] = plant_hexagons[column]
        for suffix in invariant_suffixes:
            column = f'{demand_center} {suffix}'
            hexagons[column] = plant_hexagons[column]
        status_column = f'{demand_center} production result status'
        hexagons[status_column] = plant_hexagons[status_column]
        source_column = f'{demand_center} production basis source'
        hexagons[source_column] = plant_hexagons[source_column]
        hexagons[f'{demand_center} transport result status'] = 'simulated'

    check_folder_exists("results")

    # Get lowest cost for each transport type
    for demand_center in demand_centers:
        print(f"Calculating total costs for {demand_center} begins...\n")
        if plant_type == "hydrogen":
            trucking_tranport_costs = hexagons[f'{demand_center} trucking transport and conversion costs']
            pipeline_transport_costs = hexagons[f'{demand_center} pipeline transport and conversion costs']
        elif plant_type == "ammonia":
            trucking_tranport_costs = hexagons[f'{demand_center} trucking transport costs']
            pipeline_transport_costs = hexagons[f'{demand_center} pipeline transport costs']

        hexagons[f'{demand_center} trucking total cost'] =\
            hexagons[f'{demand_center} road construction costs'] +\
                trucking_tranport_costs +\
                    hexagons[f'{demand_center} production cost'] +\
                        hexagons['Lowest water cost']
        hexagons[f'{demand_center} pipeline total cost'] =\
                pipeline_transport_costs +\
                    hexagons[f'{demand_center} production cost'] +\
                        hexagons['Lowest water cost']

        # Preserve NaN where production is infeasible under both delivery modes.
        hexagons[f'{demand_center} lowest cost'] = hexagons[[
            f'{demand_center} trucking total cost',
            f'{demand_center} pipeline total cost',
        ]].min(axis=1, skipna=True)
            
    print("\nCalculations complete.\n")
    hexagons.to_file(str(snakemake.output), driver='GeoJSON', encoding='utf-8')

if __name__ == "__main__":
    main()
