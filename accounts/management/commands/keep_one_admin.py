from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q


def full_name(user):
    return ' '.join(f'{user.first_name} {user.last_name}'.split())


class Command(BaseCommand):
    help = (
        'Make one named account the only administrator. Every other administrator loses admin rights '
        'but keeps their customer account and orders. Shows the plan unless --apply is given.'
    )

    def add_arguments(self, parser):
        parser.add_argument('--keep', required=True, help='Full name of the one administrator to keep, e.g. "Byiringiro Joseph".')
        parser.add_argument('--apply', action='store_true', help='Make the change. Without this flag nothing is changed.')

    def handle(self, *args, **options):
        User = get_user_model()
        wanted = ' '.join(options['keep'].split()).casefold()
        matches = [user for user in User.objects.all() if full_name(user).casefold() == wanted]
        if len(matches) != 1:
            raise CommandError(f'Found {len(matches)} accounts named "{options["keep"]}". Need exactly one. Nothing was changed.')

        keeper = matches[0]
        others = User.objects.filter(Q(is_staff=True) | Q(is_superuser=True)).exclude(pk=keeper.pk).order_by('id')

        self.stdout.write(f'Keep as the only administrator: {keeper.username} - {full_name(keeper)}')
        if not keeper.is_superuser or not keeper.is_staff or not keeper.is_active:
            self.stdout.write('  This account will be made an active superuser.')
        for user in others:
            self.stdout.write(f'Remove admin rights (account and orders are kept): {user.username} - {full_name(user)}')

        if not options['apply']:
            self.stdout.write(self.style.WARNING('Nothing changed. Run again with --apply to make this change.'))
            return

        with transaction.atomic():
            keeper.is_active = True
            keeper.is_staff = True
            keeper.is_superuser = True
            keeper.save(update_fields=['is_active', 'is_staff', 'is_superuser'])
            removed = others.update(is_staff=False, is_superuser=False)
        self.stdout.write(self.style.SUCCESS(f'Done. Admin rights removed from {removed} account(s).'))
