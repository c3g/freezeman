import reversion
import json


from django.contrib.auth import get_user_model
import django.db.models.deletion
from django.db import migrations, models

ADMIN_USERNAME = 'biobankadmin'

def add_workflow_platform(apps, schema_editor):
    Workflow = apps.get_model('fms_core', 'Workflow')
    Platform = apps.get_model('fms_core', 'Platform')

    WORKFLOWS_PLATFORM = {
        "PCR-free Illumina": "ILLUMINA",
        "PCR-enriched Illumina": "ILLUMINA",
        "WGBS Illumina": "ILLUMINA",
        "RNASeq Illumina": "ILLUMINA",
        "miRNA Illumina": "ILLUMINA",
        "PCR-free DNBSEQ": "DNBSEQ",
        "PCR-enriched Capture Exome Illumina": "ILLUMINA",
        "WGBS Capture MCC Illumina": "ILLUMINA",
        "Ready-to-Sequence Illumina": "ILLUMINA",
        "Ready-to-Sequence Conversion DNBSEQ": "DNBSEQ",
        "Axiom Genotyping": "AXIOM_ARRAY",
        "Infinium Genotyping": "ILLUMINA_ARRAY",
        "PCR-free Illumina with ID Check": "ILLUMINA",
        "PCR-enriched Illumina with ID Check": "ILLUMINA",
        "WGBS Illumina with ID Check": "ILLUMINA",
        "RNASeq Illumina with ID Check": "ILLUMINA",
        "miRNA Illumina with ID Check": "ILLUMINA",
        "PCR-free DNBSEQ with ID Check": "DNBSEQ",
        "PCR-enriched Capture Exome Illumina with ID Check": "ILLUMINA",
        "WGBS Capture MCC Illumina with ID Check": "ILLUMINA",
        "Ready-to-Sequence PacBio": "PACBIO_SMRT",
        "Ready-to-Sequence Ultima": "ULTIMA_GENOMICS",
        "Phage Display Illumina": "ILLUMINA",
        "TruPath Illumina": "ILLUMINA",
    }

    with reversion.create_revision(manage_manually=True):
        User = get_user_model()
        admin_user = User.objects.get(username=ADMIN_USERNAME)
        reversion.set_comment(f"Add matching platform for each pre-existing Workflow.")
        reversion.set_user(admin_user)

        platform_name_to_id = {name: id for id, name in Platform.objects.all().values_list("id", "name")}

        for workflow in Workflow.objects.all():
            workflow.platform_id = platform_name_to_id.get(WORKFLOWS_PLATFORM.get(workflow.name, None), None)
            workflow.save()
            reversion.add_to_revision(workflow)

def update_default_profile(apps, schema_editor):
    User = get_user_model()
    Profile = apps.get_model('fms_core', 'Profile')

    with reversion.create_revision(manage_manually=True):
        admin_user = User.objects.get(username=ADMIN_USERNAME)
        reversion.set_comment(f"Add empty array labwork.sample.platform-filter to the default profile.")
        reversion.set_user(admin_user)

        default_profile = Profile.objects.get(name='Default')
        preferences = json.loads(default_profile.preferences)
        preferences["labwork.sample.platform-filter"] = []
        default_profile.preferences = json.dumps(preferences)
        default_profile.save()

        reversion.add_to_revision(default_profile) 


class Migration(migrations.Migration):

    dependencies = [
        ('fms_core', '0084_v6_1_0'),
    ]

    operations = [
        migrations.RunPython(add_workflow_platform, reverse_code=migrations.RunPython.noop),
        migrations.RunPython(update_default_profile, reverse_code=migrations.RunPython.noop),
    ]