import argparse

from src.addressing import addressing
from src.companies import companies, companies_unindexed, update_company_details
from src.land_transactions import land_transactions
from src.planning_applications import planning_applications
from src.registered_buildings import registered_buildings
from src.openstreetmap import openstreetmap, generate_postcode_boundaries, print_datasets_markdown
from src.osm_notes import openstreetmap_notes
from src.global_ml_building_footprints import global_ml_building_footprints
from src.mapillary import mapillary
from src.elevation import elevation
from src.wikidata_datasets import wikidata
from src.reports import reports
from src.helpers import log

"""
Isle of Man opendata transformation script

"""


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="Isle of Man opendata transformation script")

    parser.add_argument('--companies-latest', action='store_true',
                        help='Run the Companies Registry latest update')
    parser.add_argument('--companies-latest-details', action='store_true',
                        help='Fetch additional company details for latest companies')
    parser.add_argument('--companies-unindexed', action='store_true',
                        help='Run only the Companies Registry unindexed numbers update')

    parser.add_argument('--companies-details-live', action='store_true',
                        help='Fetch company details for all live companies')
    parser.add_argument('--companies-details-non-live', action='store_true',
                        help='Fetch company details for all non-live companies')
    parser.add_argument('--companies-details-new', action='store_true',
                        help='Fetch company details for any new companies not previously fetched')
    parser.add_argument('--companies-details-max', type=int, default=None,
                        help='Maximum number of company details requests to perform (None = all)')
    parser.add_argument('--companies-details-min-sleep', type=float, default=1.0,
                        help='Minimum sleep between company details requests (seconds)')
    parser.add_argument('--companies-details-max-sleep', type=float, default=3.0,
                        help='Maximum sleep between company details requests (seconds)')
    parser.add_argument('--companies-details-force', action='store_true',
                        help='Force re-checking details for companies already fetched')

    parser.add_argument('--land-transactions', action='store_true', help='Run the Land Transactions update')
    parser.add_argument('--land-transactions-skip-download', action='store_true',
                        help='Reprocess the local Land Transactions file without checking for a new one')

    parser.add_argument('--planning-applications', action='store_true', help='Run the Planning Applications update')
    parser.add_argument('--update-weekly-planning', action='store_true',
                        help='Download only the weekly planning application files, and update the outputs')
    parser.add_argument('--update-annual-planning', action='store_true',
                        help='Download only the annual planning application files, and update the outputs')

    parser.add_argument('--addressing', action='store_true',
                        help='Split company and planning application addresses into their parts, from the local files')

    parser.add_argument('--registered-buildings', action='store_true',
                        help='Download the Protected Buildings Register and the de-registered buildings list')

    parser.add_argument('--openstreetmap', action='store_true', help='Run the OpenStreetMap update')
    parser.add_argument('--openstreetmap-overpass', action='store_true',
                        help='Download OpenStreetMap data by querying the Overpass API instead of the Geofabrik extract')
    parser.add_argument('--generate-postcode-boundaries', action='store_true',
                        help='Run only the postcode boundaries generation from OpenStreetMap data')
    parser.add_argument('--openstreetmap-notes', action='store_true',
                        help='Download the open OpenStreetMap notes from the OpenStreetMap API')
    parser.add_argument('--openstreetmap-markdown', action='store_true',
                        help='Run only the OpenStreetMap markdown generation (and datasets.json)')

    parser.add_argument(
        '--global-ml-building-footprints',
        action='store_true',
        help='Run the Global ML Building Footprints update'
    )

    parser.add_argument('--mapillary', action='store_true',
                        help='Run the Mapillary image sequences update (needs MAPILLARY_ACCESS_TOKEN)')

    parser.add_argument('--elevation', action='store_true',
                        help='Download the Copernicus elevation data and make the hill shading from it')

    parser.add_argument('--wikidata', action='store_true',
                        help='Run the Wikidata update: country names in Manx, Manx place names and registered buildings')

    parser.add_argument('--reports', action='store_true', help='Regenerate the HTML reports in reports/')

    args = parser.parse_args()

    # Determine if any specific argument was provided.
    # If no specific argument is provided, `run_all` will be True, and we run everything in interactive mode.
    # If any specific argument is provided, `run_all` will be False, and we run only the specified tasks in non-interactive mode.
    run_all = not any(vars(args).values())
    interactive = run_all

    # Companies Registry
    if args.companies_latest or args.companies_unindexed or args.companies_latest_details or run_all:
        log('Updating Companies Registry data...')
        companies(
            latest=args.companies_latest,
            unindexed=args.companies_unindexed,
            details=args.companies_latest_details,
            interactive=interactive
        )

    # Companies details retrieval (can be combined). We call the helper with flags.
    if args.companies_details_live or args.companies_details_non_live or args.companies_details_new:
        log('Fetching Companies Registry details...')
        # choose target based on args; allow multiple targets by passing list
        targets = []
        if args.companies_details_live:
            targets.append('live')
        if args.companies_details_non_live:
            targets.append('non-live')
        if args.companies_details_new:
            targets.append('new')

        # call function to perform requests
        # update_company_details accepts a list of targets and other options
        update_company_details(
            targets=targets,
            max_requests=args.companies_details_max,
            min_sleep=args.companies_details_min_sleep,
            max_sleep=args.companies_details_max_sleep,
            force=args.companies_details_force,
            interactive=interactive
        )

    # Land Transactions
    if args.land_transactions or run_all:
        log('Updating Land Transactions data...')
        land_transactions(interactive=interactive, skip_download=args.land_transactions_skip_download)

    # Planning Applications
    if args.planning_applications or run_all:
        log('Updating Planning Applications data...')
        planning_applications(interactive=interactive, update_weekly=True, update_annual=True, process=True)

    # just the weekly or annual files, then the outputs, which the reports are built from
    if args.update_weekly_planning or args.update_annual_planning:
        planning_applications(interactive=interactive, update_weekly=args.update_weekly_planning,
                              update_annual=args.update_annual_planning, process=True)

    # Registered Buildings
    if args.registered_buildings or run_all:
        log('Updating Registered Buildings data...')
        registered_buildings(interactive=interactive)

    # OpenStreetMap
    if args.openstreetmap or args.openstreetmap_overpass or run_all:
        log('Updating OpenStreetMap data...')
        openstreetmap(interactive=interactive,
                      download_source="overpass" if args.openstreetmap_overpass else "geofabrik")

    if args.generate_postcode_boundaries or run_all:
        log('Generating postcode boundaries...')
        generate_postcode_boundaries(interactive=interactive)

    if args.openstreetmap_notes or run_all:
        log('Updating OpenStreetMap notes...')
        openstreetmap_notes(interactive=interactive)

    if args.openstreetmap_markdown or run_all:
        log('Generating OpenStreetMap markdown...')
        print_datasets_markdown(interactive=interactive)

    # Global ML Building Footprints
    if args.global_ml_building_footprints or run_all:
        log('Updating Global ML Building Footprints data...')
        global_ml_building_footprints(interactive=interactive)

    # Mapillary
    if args.mapillary or run_all:
        log('Updating Mapillary sequences...')
        mapillary(interactive=interactive)

    # Elevation and hill shading: after OpenStreetMap, for its coastline
    if args.elevation or run_all:
        log('Updating elevation and hill shading...')
        elevation(interactive=interactive)

    # Wikidata
    if args.wikidata or run_all:
        log('Updating Wikidata datasets...')
        wikidata(interactive=interactive)

    # Addresses in companies and planning applications: after OpenStreetMap, for its latest street and place names
    if args.addressing or run_all:
        log('Splitting addresses...')
        addressing()

    # Reports
    if args.reports or run_all:
        log('Generating reports...')
        reports(interactive=interactive)

    log('Update complete.')
