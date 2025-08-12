from django.core.management.base import BaseCommand
from health_analysis.models import AnalysisType


class Command(BaseCommand):
    help = 'Populate database with common health analysis types'

    def handle(self, *args, **options):
        analysis_types = [
            {
                'name': 'Vitamin D',
                'common_names': ['25(OH)D', '25-Hydroxyvitamin D', 'Calcidiol', 'Vitamin D Total'],
                'standard_unit': 'ng/ml',
                'reference_range_min': 30.0,
                'reference_range_max': 100.0,
                'description': 'Measures the level of vitamin D in blood. Important for bone health and immune function.'
            },
            {
                'name': 'Vitamin B12',
                'common_names': ['Cobalamin', 'Cyanocobalamin', 'B12'],
                'standard_unit': 'pg/ml',
                'reference_range_min': 300.0,
                'reference_range_max': 900.0,
                'description': 'Essential for red blood cell formation and nervous system function.'
            },
            {
                'name': 'Iron',
                'common_names': ['Serum Iron', 'Fe'],
                'standard_unit': 'μg/dl',
                'reference_range_min': 60.0,
                'reference_range_max': 170.0,
                'description': 'Essential mineral for oxygen transport and energy production.'
            },
            {
                'name': 'Ferritin',
                'common_names': ['Serum Ferritin'],
                'standard_unit': 'ng/ml',
                'reference_range_min': 15.0,
                'reference_range_max': 150.0,
                'description': 'Protein that stores iron; indicates iron stores in the body.'
            },
            {
                'name': 'Zinc',
                'common_names': ['Serum Zinc', 'Zn'],
                'standard_unit': 'μg/dl',
                'reference_range_min': 70.0,
                'reference_range_max': 120.0,
                'description': 'Essential mineral for immune function and wound healing.'
            },
            {
                'name': 'Magnesium',
                'common_names': ['Serum Magnesium', 'Mg'],
                'standard_unit': 'mg/dl',
                'reference_range_min': 1.7,
                'reference_range_max': 2.2,
                'description': 'Important for muscle and nerve function, blood sugar control.'
            },
            {
                'name': 'Calcium',
                'common_names': ['Total Calcium', 'Serum Calcium', 'Ca'],
                'standard_unit': 'mg/dl',
                'reference_range_min': 8.5,
                'reference_range_max': 10.5,
                'description': 'Essential for bone health, muscle function, and blood clotting.'
            },
            {
                'name': 'Folate',
                'common_names': ['Folic Acid', 'Vitamin B9'],
                'standard_unit': 'ng/ml',
                'reference_range_min': 3.0,
                'reference_range_max': 17.0,
                'description': 'B vitamin important for DNA synthesis and red blood cell formation.'
            },
            {
                'name': 'Vitamin C',
                'common_names': ['Ascorbic Acid'],
                'standard_unit': 'mg/dl',
                'reference_range_min': 0.4,
                'reference_range_max': 2.0,
                'description': 'Antioxidant vitamin important for immune function and collagen synthesis.'
            },
            {
                'name': 'TSH',
                'common_names': ['Thyroid Stimulating Hormone'],
                'standard_unit': 'mIU/L',
                'reference_range_min': 0.4,
                'reference_range_max': 4.0,
                'description': 'Hormone that regulates thyroid function.'
            },
            {
                'name': 'Free T4',
                'common_names': ['Free Thyroxine', 'FT4'],
                'standard_unit': 'ng/dl',
                'reference_range_min': 0.8,
                'reference_range_max': 1.8,
                'description': 'Active thyroid hormone that regulates metabolism.'
            },
            {
                'name': 'Free T3',
                'common_names': ['Free Triiodothyronine', 'FT3'],
                'standard_unit': 'pg/ml',
                'reference_range_min': 2.3,
                'reference_range_max': 4.2,
                'description': 'Active thyroid hormone that affects metabolism and energy.'
            }
        ]

        created_count = 0
        updated_count = 0

        for analysis_data in analysis_types:
            analysis_type, created = AnalysisType.objects.get_or_create(
                name=analysis_data['name'],
                defaults=analysis_data
            )
            
            if created:
                created_count += 1
                self.stdout.write(
                    self.style.SUCCESS(f'Created: {analysis_type.name}')
                )
            else:
                # Update existing record with new data
                for key, value in analysis_data.items():
                    if key != 'name':  # Don't update the name field
                        setattr(analysis_type, key, value)
                analysis_type.save()
                updated_count += 1
                self.stdout.write(
                    self.style.WARNING(f'Updated: {analysis_type.name}')
                )

        self.stdout.write(
            self.style.SUCCESS(
                f'\nSummary: {created_count} created, {updated_count} updated'
            )
        )
