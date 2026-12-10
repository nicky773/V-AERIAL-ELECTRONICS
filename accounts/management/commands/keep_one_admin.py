from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q

from messaging.models import CustomerMessage


def full_name(user):
    return ' '.join(f'{user.first_name} {user.last_name}'.split())


def history_count(user):
    """Orders, customer messages and reviews. An account with any of these is never deleted."""
    return user.orders.count() + CustomerMessage.objects.filter(user=user).count() + user.reviews.count()


class Command(BaseCommand):
    help = (
        'Make one account the only administrator, chosen by full name or by email. Every other administrator '
        'becomes a customer: the account and its orders are kept and only admin rights are removed. '
        'Add --delete-without-history to delete those with no orders, messages or reviews instead. '
        'Shows the plan unless --apply is given.'
    )

    def add_arguments(self, parser):
        group = parser.add_mutually_exclusive_group(required=True)
        group.add_argument('--keep', help='Full name of the one administrator to keep, e.g. "Byiringiro Joseph".')
        group.add_argument('--keep-email', help='Email of the one administrator to keep, e.g. aerialelectronics0@gmail.com.')
        parser.add_argument('--delete-without-history', action='store_true',
                            help='Delete other administrators who have no orders, messages or reviews, instead of only removing their admin rights.')
        parser.add_argument('--apply', action='store_true', help='Make the change. Without this flag nothing is changed.')

    def find_keeper(self, options):
        User = get_user_model()
        if options['keep_email']:
            label = options['keep_email'].strip()
            matches = list(User.objects.filter(Q(email__iexact=label) | Q(username__iexact=label)))
        else:
            label = options['keep']
            wanted = ' '.join(label.split()).casefold()
            matches = [user for user in User.objects.all() if full_name(user).casefold() == wanted]
        if len(matches) != 1:
            raise CommandError(f'Found {len(matches)} accounts for "{label}". Need exactly one. Nothing was changed.')
        return matches[0]

    def handle(self, *args, **options):
        User = get_user_model()
        delete_empty = options['delete_without_history']
        keeper = self.find_keeper(options)
        others = list(User.objects.filter(Q(is_staff=True) | Q(is_superuser=True)).exclude(pk=keeper.pk).order_by('id'))
        plan = [(user, history_count(user)) for user in others]

        self.stdout.write(f'Keep as the only administrator: {keeper.username} - {full_name(keeper)}')
        if not (keeper.is_superuser and keeper.is_staff and keeper.is_active):
            self.stdout.write('  This account will be made an active superuser.')
        for user, records in plan:
            name = f'{user.username} - {full_name(user)}'
            if delete_empty and not records:
                self.stdout.write(f'Delete account (no orders, messages or reviews): {name}')
            elif records:
                self.stdout.write(f'Make customer, keep account and its {records} order/message/review record(s): {name}')
            else:
                self.stdout.write(f'Make customer: {name}')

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
                if delete_empty and not records:
                    user.delete()
                    deleted += 1
                else:
                    user.is_staff = False
                    user.is_superuser = False
                    user.save(update_fields=['is_staff', 'is_superuser'])
                    demoted += 1
        self.stdout.write(self.style.SUCCESS(f'Done. Made {demoted} account(s) customers. Deleted {deleted} account(s).'))
