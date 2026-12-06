import 'models.dart';

/// Everything the customer has chosen so far; carried through CS-07…CS-11.
class BookingDraft {
  BookingDraft(this.service);

  final ServiceType service;
  Place? pickup;
  Place? dropoff;
  final items = <ItemDraft>[];
  final photoIds = <String>[];
  String description = '';
  bool declared = false;
  int helpers = 0;
  int floorsPickup = 0;
  int floorsDropoff = 0;
  QuoteOption? option;
  bool placeholderPrices = false;

  /// One key per booking attempt; kept across retries of the same booking.
  String? idempotencyKey;

  bool get photosRequired => items.any((i) => i.category.requiresPhoto);
  int get pieces => items.fold(0, (n, i) => n + i.quantity);
  int get weightG => items.fold(0, (n, i) => n + i.quantity * (i.weightG ?? 0));
}
