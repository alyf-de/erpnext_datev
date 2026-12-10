import unittest

from erpnext_datev.utils.automatic_accounts import AUTOMATIC_ACCOUNTS, get_automatic_account


class TestGetAutomaticAccount(unittest.TestCase):
	def test_skr04_accounts_with_rate(self):
		self.assertEqual(get_automatic_account("4400", "04", 4), (19, "3806"))
		self.assertEqual(get_automatic_account("4409", "04", 4), (19, "3806"))
		self.assertEqual(get_automatic_account("4300", "04", 4), (7, "3801"))
		self.assertEqual(get_automatic_account("5400", "04", 4), (19, "1406"))
		self.assertEqual(get_automatic_account("5300", "04", 4), (7, "1401"))

	def test_skr03_accounts_with_rate(self):
		self.assertEqual(get_automatic_account("8400", "03", 4), (19, "1776"))
		self.assertEqual(get_automatic_account("8300", "03", 4), (7, "1771"))
		self.assertEqual(get_automatic_account("3400", "03", 4), (19, "1576"))
		self.assertEqual(get_automatic_account("3300", "03", 4), (7, "1571"))

	def test_longer_account_numbers(self):
		self.assertEqual(get_automatic_account("44000", "04", 5), (19, "38060"))
		self.assertEqual(get_automatic_account("440000", "04", 6), (19, "380600"))
		self.assertEqual(get_automatic_account("840000", "03", 6), (19, "177600"))
		self.assertEqual(get_automatic_account("440010", "04", 6), (None, None))
		self.assertEqual(get_automatic_account("840000", "03", 6), (19, "177600"))

		# individual account: automatic assumed, rate not safe
		self.assertEqual(get_automatic_account("44001", "04", 5), (None, None))
		self.assertEqual(get_automatic_account("84001", "03", 5), (None, None))

	def test_automatic_accounts_without_rate(self):
		self.assertEqual(get_automatic_account("4125", "04", 4), (None, None))  # intra-EU, tax-free
		self.assertEqual(get_automatic_account("41250", "04", 5), (None, None))
		self.assertEqual(get_automatic_account("5425", "04", 4), (None, None))  # intra-EU acquisition
		self.assertEqual(get_automatic_account("4736", "04", 4), (None, None))  # cash discount
		self.assertEqual(get_automatic_account("8125", "03", 4), (None, None))
		self.assertEqual(get_automatic_account("3120", "03", 4), (None, None))  # § 13b

	def test_accounts_of_earlier_editions(self):
		for account_number in ("4566", "4576", "4579", "5722", "5723"):
			self.assertEqual(get_automatic_account(account_number, "04", 4), (None, None))

		# automatic in the chart valid for 2023 only
		self.assertEqual(get_automatic_account("4735", "04", 4), (None, None))
		self.assertEqual(get_automatic_account("8735", "03", 4), (None, None))
		self.assertIsNone(get_automatic_account("8735", "04", 4))

		for account_number in ("8516", "8576", "8579"):
			self.assertEqual(get_automatic_account(account_number, "03", 4), (None, None))

	def test_accounts_without_automatic(self):
		self.assertIsNone(get_automatic_account("4200", "04", 4))
		self.assertIsNone(get_automatic_account("8200", "03", 4))
		self.assertIsNone(get_automatic_account("4420", "04", 4))  # first number after a range
		self.assertIsNone(get_automatic_account("3806", "04", 4))  # tax account
		# SKR03 number in SKR04 and the other way round
		self.assertIsNone(get_automatic_account("8400", "04", 4))
		self.assertIsNone(get_automatic_account("4400", "03", 4))

	def test_invalid_input(self):
		self.assertIsNone(get_automatic_account(None, "04", 4))
		self.assertIsNone(get_automatic_account("", "04", 4))
		self.assertIsNone(get_automatic_account("12A0", "04", 4))
		self.assertIsNone(get_automatic_account("4400", "", 4))
		self.assertIsNone(get_automatic_account("4400", None, 4))

	def test_debtor_and_creditor_numbers(self):
		self.assertIsNone(get_automatic_account("10001", "04", 4))
		self.assertIsNone(get_automatic_account("44000", "04", 4))
		self.assertIsNone(get_automatic_account("440000", "04", 5))
		self.assertIsNone(get_automatic_account("4400", "04", 5))


class TestAutomaticAccountsTable(unittest.TestCase):
	def test_charts(self):
		self.assertEqual(list(AUTOMATIC_ACCOUNTS), ["03", "04"])

	def test_number_of_ranges(self):
		# A missing account means that DATEV calculates tax twice. Change these numbers only
		# together with a check against the DATEV chart.
		self.assertEqual(len(AUTOMATIC_ACCOUNTS["03"]), 198)
		self.assertEqual(len(AUTOMATIC_ACCOUNTS["04"]), 199)

	def test_ranges_are_sorted_and_do_not_overlap(self):
		for skr, ranges in AUTOMATIC_ACCOUNTS.items():
			previous_last = 0
			for first, last, _rate, _tax_account in ranges:
				with self.subTest(skr=skr, first=first):
					self.assertGreaterEqual(first, 1000)
					self.assertLessEqual(last, 9999)
					self.assertLessEqual(first, last)
					self.assertGreater(first, previous_last)
				previous_last = last

	def test_rate_and_tax_account(self):
		tax_accounts = {
			"03": {19: (1576, 1776), 7: (1571, 1771)},
			"04": {19: (1406, 3806), 7: (1401, 3801)},
		}
		for skr, ranges in AUTOMATIC_ACCOUNTS.items():
			for first, _last, rate, tax_account in ranges:
				with self.subTest(skr=skr, first=first):
					self.assertIn(rate, (7, 19, None))
					if rate is None:
						self.assertIsNone(tax_account)
					else:
						self.assertIn(tax_account, tax_accounts[skr][rate])

	def test_number_of_rate_entries(self):
		rate_entries_skr03 = [entry for entry in AUTOMATIC_ACCOUNTS["03"] if entry[2]]
		rate_entries_skr04 = [entry for entry in AUTOMATIC_ACCOUNTS["04"] if entry[2]]
		self.assertEqual(len(rate_entries_skr03), 36)
		self.assertEqual(len(rate_entries_skr04), 35)
