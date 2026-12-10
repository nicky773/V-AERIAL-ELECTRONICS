from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q

from messaging.models import CustomerMessage


def full_name(user):
    return ' '.join(f'{user.first_name} {user.last_name}'.split())


def history_count(user):
    """Orders, customer messages and reviews. An account with any of these is kept, so the history is not lost."""
    return user.orders.count() + CustomerMessage.objects.filter(user=user).count() + user.reviews.count()


class Command(BaseCommand):
    help = (
        'Make one account the only administrator, chosen by full name or by email. Other administrators with '
        'no orders, messages or reviews are deleted. Other administrators with history keep their account and '
        'lose admin rights. Shows the plan unless --apply is given.'
    )

    def add_arguments(self, parser):
        group = parser.add_mutually_exclusive_group(required=True)
        group.add_argument('--keep', help='Full name of the one administrator to keep, e.g. "Byiringiro Joseph".')
        group.add_argument('--keep-email', help='Email of the one administrator to keep, e.g. aerialelectronics0@gmail.com.')
        parser.add_argument('--apply', action='store_true', help='Make the change. Without this flag nothing is changed.')

    def find_keeper(self, options):
        User = get_user_model()
        if options['keep_email']:
            email = options['keep_email'].strip()
            label = email
            matches = list(User.objects.filter(Q(email__iexact=email) | Q(username__iexact=email)))
        else:
            label = options['keep']
            wanted = ' '.join(label.split()).casefold()
            matches = [user for user in User.objects.all() if full_name(user).casefold() == wanted]
        if len(matches) != 1:
            raise CommandError(f'Found {len(matches)} accounts for "{label}". Need exactly one. Nothing was changed.')
        return matches[0]

    def handle(self, *args, **options):
        User = get_user_model()
        keeper = self.find_keeper(options)
        others = list(User.objects.filter(Q(is_staff=True) | Q(is_superuser=True)).exclude(pk=keeper.pk).order_by('id'))
        plan = [(user, history_count(user)) for user in others]

        self.stdout.write(f'Keep as the only administrator: {keeper.username} - {full_name(keeper)}')
        if not (keeper.is_superuser and keeper.is_staff and keeper.is_active):
            self.stdout.write('  This account will be made an active superuser.')
        for user, records in plan:
            if records:
                self.stdout.write(f'Remove admin rights, keep account and its {records} order/message/review record(s): {user.username} - {full_name(user)}')
            else:
                self.stdout.write(f'Delete account (no orders, messages or reviews): {user.username} - {full_name(user)}')

        if not options['apply']:
            self.stdout.write(self.style.WARNING('Nothing changed. Run again with --apply to make this change.'))
            return

        deleted = demoted = 0
        with transaction.atomic():
            keeper.is_active = True
            keeper.is_staff = True
            keeper.is_superuser = True
            keeper.save(update_fields=['is_active', 'is_staff', 'is_superuser'])
            for user, records in plan:
                if records:
                    user.is_staff = False
                    user.is_superuser = False
                    user.save(update_fields=['is_staff', 'is_superuser'])
                    demoted += 1
                else:
                    user.delete()
                    deleted += 1
        self.stdout.write(self.style.SUCCESS(f'Done. Deleted {deleted} account(s). Removed admin rights from {demoted} account(s) with history.'))
