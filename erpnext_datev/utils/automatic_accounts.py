"""DATEV accounts with an automatic tax function (SKR03 and SKR04)."""

# Every account or range that has the function AV (automatic input tax) or AM (automatic output
# tax) in the DATEV charts valid for 2026 (Art.-Nr. 11174 and 11175). DATEV calculates tax on a
# booking to these accounts unless the row has the BU-Schlüssel "40".
#
# Format: (first, last, rate, tax_account), inclusive 4-digit ranges, sorted.
# `rate` and `tax_account` are set only for plain domestic accounts with one tax row at 19 % or 7 %.
# For all other accounts (tax-free, intra-EU, § 13a, § 13b, § 25, cash discounts, prepayments,
# bad debts, sales of assets, private use, other rates) they are None.
#
# Entries with the comment "not automatic in the 2026 chart" had the function in earlier editions.
# They stay in the table because exports for earlier years still need "40" on them.
# fmt: off
AUTOMATIC_ACCOUNTS = {
	"03": [
		# prepayments made
		(1511, 1511, None, None), (1512, 1512, None, None), (1517, 1517, None, None),
		(1518, 1518, None, None),
		# prepayments received
		(1711, 1711, None, None), (1712, 1712, None, None), (1714, 1714, None, None),
		(1717, 1717, None, None), (1718, 1718, None, None),
		# bad debts
		(2401, 2401, None, None), (2402, 2402, None, None), (2403, 2403, None, None),
		(2406, 2406, None, None), (2408, 2408, None, None), (2431, 2431, None, None),
		(2436, 2436, None, None),
		# rental income
		(2751, 2751, None, None), (2752, 2752, 19, 1776),
		# raw materials and supplies
		(3010, 3019, 7, 1571), (3030, 3039, 19, 1576), (3060, 3060, None, None), (3062, 3063, None, None),
		(3066, 3066, None, None), (3067, 3067, None, None), (3070, 3070, None, None),
		(3071, 3071, None, None), (3075, 3075, None, None), (3076, 3076, None, None),
		(3089, 3089, None, None), (3091, 3091, 7, 1571), (3092, 3092, 19, 1576),
		# services, § 13b
		(3106, 3106, 19, 1576), (3108, 3108, 7, 1571), (3110, 3110, None, None), (3113, 3113, None, None),
		(3115, 3115, None, None), (3120, 3121, None, None), (3123, 3123, None, None),
		(3125, 3126, None, None), (3130, 3130, None, None), (3133, 3133, None, None),
		(3135, 3135, None, None), (3140, 3141, None, None), (3143, 3143, None, None),
		(3145, 3146, None, None), (3150, 3150, None, None), (3151, 3151, None, None),
		(3153, 3153, None, None), (3154, 3154, None, None),
		# goods
		(3300, 3309, 7, 1571), (3347, 3347, 7, 1571), (3400, 3409, 19, 1576), (3418, 3418, 19, 1576),
		(3420, 3424, None, None), (3425, 3429, None, None), (3430, 3430, None, None),
		(3435, 3435, None, None), (3440, 3440, None, None), (3505, 3509, None, None),
		(3540, 3549, None, None), (3550, 3550, None, None), (3552, 3552, None, None),
		(3553, 3553, None, None), (3560, 3560, None, None), (3565, 3565, None, None),
		# purchase deductions
		(3710, 3711, 7, 1571), (3714, 3714, 7, 1571), (3715, 3715, 19, 1576), (3717, 3717, None, None),
		(3718, 3718, None, None), (3720, 3721, 19, 1576), (3724, 3724, None, None),
		(3725, 3725, None, None), (3730, 3730, None, None), (3731, 3731, None, None),
		(3733, 3733, None, None), (3734, 3734, None, None), (3736, 3736, None, None),
		(3738, 3738, None, None), (3741, 3741, None, None), (3743, 3743, None, None),
		(3744, 3744, None, None), (3745, 3745, None, None), (3746, 3746, None, None),
		(3748, 3748, None, None), (3750, 3751, 7, 1571), (3754, 3754, 7, 1571), (3755, 3755, 19, 1576),
		(3760, 3761, 19, 1576), (3780, 3781, 7, 1571), (3784, 3784, 7, 1571), (3785, 3785, 19, 1576),
		(3787, 3787, None, None), (3790, 3791, 19, 1576), (3792, 3792, None, None),
		(3793, 3793, None, None), (3794, 3794, None, None), (3795, 3795, None, None),
		(3798, 3798, None, None),
		# tax-free and § 25 revenue
		(8100, 8104, None, None), (8105, 8105, None, None), (8110, 8110, None, None),
		(8120, 8120, None, None), (8125, 8125, None, None), (8130, 8130, None, None),
		(8135, 8135, None, None), (8140, 8140, None, None), (8150, 8150, None, None),
		(8160, 8160, None, None), (8165, 8165, None, None), (8191, 8191, None, None),
		(8192, 8192, None, None), (8194, 8194, None, None), (8198, 8198, None, None),
		(8199, 8199, None, None),
		# revenue
		(8290, 8290, None, None), (8300, 8309, 7, 1771), (8310, 8314, None, None),
		(8315, 8319, None, None), (8334, 8334, 7, 1771), (8335, 8335, None, None),
		(8336, 8336, None, None), (8337, 8337, None, None), (8338, 8338, None, None),
		(8339, 8339, None, None), (8340, 8349, None, None), (8400, 8409, 19, 1776), (8410, 8419, 19, 1776),
		(8449, 8449, None, None),
		# commissions
		(8514, 8514, None, None), (8515, 8515, None, None),
		(8516, 8516, None, None),  # not automatic in the 2026 chart
		(8519, 8519, 19, 1776),
		(8576, 8576, None, None),  # not automatic in the 2026 chart
		(8579, 8579, None, None),  # not automatic in the 2026 chart
		# benefits in kind, other regular income
		(8591, 8591, None, None), (8595, 8595, None, None), (8609, 8609, None, None),
		(8611, 8611, None, None), (8613, 8613, None, None), (8625, 8629, None, None),
		(8630, 8634, 7, 1771), (8640, 8644, 19, 1776), (8649, 8649, None, None),
		# sales deductions
		(8701, 8701, None, None), (8702, 8702, None, None), (8703, 8703, None, None),
		(8704, 8704, None, None), (8705, 8705, None, None), (8706, 8706, None, None),
		(8707, 8707, None, None), (8708, 8708, None, None), (8709, 8709, None, None),
		(8710, 8711, 7, 1771), (8719, 8719, None, None), (8720, 8721, 19, 1776), (8724, 8724, None, None),
		(8725, 8725, None, None), (8726, 8726, None, None), (8730, 8730, None, None),
		(8731, 8731, None, None), (8734, 8734, None, None), (8736, 8736, None, None),
		(8738, 8738, None, None), (8741, 8741, None, None), (8742, 8742, None, None),
		(8743, 8743, None, None), (8745, 8745, None, None), (8746, 8746, None, None),
		(8748, 8748, None, None), (8750, 8751, 7, 1771), (8760, 8761, 19, 1776), (8780, 8781, 7, 1771),
		(8790, 8791, 19, 1776),
		# sales of assets
		(8801, 8806, None, None), (8807, 8807, None, None), (8808, 8808, None, None),
		(8820, 8825, None, None), (8827, 8827, None, None), (8828, 8828, None, None),
		(8850, 8850, None, None), (8851, 8851, None, None), (8852, 8852, None, None),
		# private use, free transfers
		(8910, 8913, None, None), (8915, 8916, None, None), (8917, 8917, None, None),
		(8920, 8920, None, None), (8921, 8921, None, None), (8922, 8922, None, None),
		(8925, 8927, None, None), (8930, 8930, None, None), (8931, 8931, None, None),
		(8932, 8932, None, None), (8933, 8933, None, None), (8935, 8937, None, None),
		(8940, 8943, None, None), (8945, 8946, None, None), (8947, 8947, None, None),
	],
	"04": [
		# prepayments made
		(1181, 1181, None, None), (1182, 1182, None, None), (1184, 1184, None, None),
		(1186, 1186, None, None),
		# prepayments received
		(3260, 3260, None, None), (3261, 3261, None, None), (3264, 3264, None, None),
		(3270, 3270, None, None), (3272, 3272, None, None),
		# tax-free and § 25 revenue
		(4100, 4104, None, None), (4105, 4105, None, None), (4110, 4110, None, None),
		(4120, 4120, None, None), (4125, 4125, None, None), (4130, 4130, None, None),
		(4133, 4133, None, None), (4134, 4134, None, None), (4135, 4135, None, None),
		(4136, 4136, None, None), (4139, 4139, None, None), (4140, 4140, None, None),
		(4150, 4150, None, None), (4160, 4160, None, None), (4165, 4165, None, None),
		(4184, 4184, None, None),
		# revenue
		(4290, 4290, None, None), (4300, 4309, 7, 3801), (4310, 4314, None, None),
		(4315, 4319, None, None), (4334, 4334, 7, 3801), (4335, 4335, None, None),
		(4336, 4336, None, None), (4337, 4337, None, None), (4338, 4338, None, None),
		(4339, 4339, None, None), (4340, 4349, None, None), (4400, 4409, 19, 3806), (4410, 4419, 19, 3806),
		(4449, 4449, None, None),
		# commissions
		(4564, 4564, None, None), (4565, 4565, None, None),
		(4566, 4566, None, None),  # not automatic in the 2026 chart
		(4569, 4569, 19, 3806),
		(4576, 4576, None, None),  # not automatic in the 2026 chart
		(4579, 4579, None, None),  # not automatic in the 2026 chart
		# private use, free transfers
		(4610, 4615, None, None), (4616, 4616, None, None), (4620, 4626, None, None),
		(4630, 4635, None, None), (4636, 4636, None, None), (4640, 4644, None, None),
		(4645, 4645, None, None), (4646, 4646, None, None), (4650, 4655, None, None),
		(4656, 4656, None, None), (4660, 4666, None, None), (4670, 4675, None, None),
		(4676, 4676, None, None), (4680, 4684, None, None), (4686, 4687, None, None),
		# sales deductions
		(4701, 4701, None, None), (4702, 4702, None, None), (4703, 4703, None, None),
		(4704, 4704, None, None), (4705, 4705, None, None), (4706, 4706, None, None),
		(4707, 4707, None, None), (4708, 4708, None, None), (4709, 4709, None, None),
		(4710, 4711, 7, 3801), (4719, 4719, None, None), (4720, 4721, 19, 3806), (4724, 4724, None, None),
		(4725, 4725, None, None), (4726, 4726, None, None), (4730, 4730, None, None),
		(4731, 4731, None, None), (4734, 4734, None, None), (4736, 4736, None, None),
		(4738, 4738, None, None), (4741, 4741, None, None), (4742, 4742, None, None),
		(4743, 4743, None, None), (4745, 4745, None, None), (4746, 4746, None, None),
		(4748, 4748, None, None), (4750, 4751, 7, 3801), (4760, 4761, 19, 3806), (4780, 4781, 7, 3801),
		(4790, 4791, 19, 3806),
		# other regular income, sales of assets
		(4834, 4834, None, None), (4836, 4836, 19, 3806), (4841, 4841, None, None),
		(4842, 4842, None, None), (4844, 4844, None, None), (4845, 4845, None, None),
		(4848, 4848, None, None), (4861, 4861, None, None), (4862, 4862, 19, 3806),
		(4865, 4865, None, None), (4866, 4866, None, None), (4867, 4867, None, None),
		# benefits in kind
		(4941, 4941, None, None), (4945, 4945, None, None), (4947, 4947, None, None),
		(4948, 4948, None, None),
		# raw materials and supplies
		(5110, 5119, 7, 1401), (5130, 5139, 19, 1406), (5160, 5160, None, None), (5162, 5163, None, None),
		(5166, 5166, None, None), (5167, 5167, None, None), (5170, 5170, None, None),
		(5171, 5171, None, None), (5175, 5175, None, None), (5176, 5176, None, None),
		(5189, 5189, None, None), (5191, 5191, 7, 1401), (5192, 5192, 19, 1406),
		# goods
		(5300, 5309, 7, 1401), (5347, 5347, 7, 1401), (5400, 5409, 19, 1406), (5418, 5418, 19, 1406),
		(5420, 5424, None, None), (5425, 5429, None, None), (5430, 5430, None, None),
		(5435, 5435, None, None), (5440, 5440, None, None), (5505, 5509, None, None),
		(5540, 5549, None, None), (5550, 5550, None, None), (5552, 5552, None, None),
		(5553, 5553, None, None), (5560, 5560, None, None), (5565, 5565, None, None),
		# purchase deductions
		(5710, 5711, 7, 1401), (5714, 5714, 7, 1401), (5715, 5715, 19, 1406), (5717, 5717, None, None),
		(5718, 5718, None, None), (5720, 5721, 19, 1406),
		(5722, 5722, None, None),  # not automatic in the 2026 chart
		(5723, 5723, None, None),  # not automatic in the 2026 chart
		(5724, 5724, None, None), (5725, 5725, None, None), (5730, 5730, None, None),
		(5731, 5731, None, None), (5733, 5733, None, None), (5734, 5734, None, None),
		(5736, 5736, None, None), (5738, 5738, None, None), (5741, 5741, None, None),
		(5743, 5743, None, None), (5744, 5744, None, None), (5745, 5745, None, None),
		(5746, 5746, None, None), (5748, 5748, None, None), (5750, 5751, 7, 1401), (5754, 5754, 7, 1401),
		(5755, 5755, 19, 1406), (5760, 5761, 19, 1406), (5780, 5781, 7, 1401), (5784, 5784, 7, 1401),
		(5785, 5785, 19, 1406), (5787, 5787, None, None), (5790, 5791, 19, 1406), (5792, 5792, None, None),
		(5793, 5793, None, None), (5794, 5794, None, None), (5795, 5795, None, None),
		(5798, 5798, None, None),
		# services, § 13b
		(5906, 5906, 19, 1406), (5908, 5908, 7, 1401), (5910, 5910, None, None), (5913, 5913, None, None),
		(5915, 5915, None, None), (5920, 5921, None, None), (5923, 5923, None, None),
		(5925, 5926, None, None), (5930, 5930, None, None), (5933, 5933, None, None),
		(5935, 5935, None, None), (5940, 5941, None, None), (5943, 5943, None, None),
		(5945, 5946, None, None), (5950, 5950, None, None), (5951, 5951, None, None),
		(5953, 5953, None, None), (5954, 5954, None, None),
		# bad debts, sales of assets
		(6281, 6281, None, None), (6286, 6286, None, None), (6884, 6884, None, None),
		(6885, 6885, None, None), (6888, 6888, None, None), (6931, 6931, None, None),
		(6932, 6932, None, None), (6933, 6933, None, None), (6936, 6936, None, None),
		(6938, 6938, None, None),
	],
}

# More accounts that had the function AV or AM in the charts valid for 2023, but not in 2026.
# The editions of 2024 and 2025 were not compared.
EARLIER_AUTOMATIC_ACCOUNTS = {
	"03": {
		3152, 3155, 3348, 3419, 3732, 3735, 3737, 3739, 3740, 3742, 3747, 3749, 3788, 3789, 3796, 3797,
		8196, 8333, 8574, 8575, 8732, 8735, 8747, 8749,
	},
	"04": {
		4186, 4333, 4574, 4575, 4732, 4735, 4747, 4749, 5348, 5419, 5732, 5735, 5737, 5739, 5740, 5742,
		5747, 5749, 5788, 5789, 5796, 5797, 5952, 5955,
	},
}
# fmt: on


def get_automatic_account(account_number, skr, account_number_length):
	"""Return None if the account has no automatic function, else (rate, tax_account)."""
	if skr not in AUTOMATIC_ACCOUNTS or not account_number or not account_number.isdecimal():
		return None

	# A debtor or creditor number is one digit longer and is never automatic.
	if len(account_number) != account_number_length or skr not in AUTOMATIC_ACCOUNTS:
		return None

	standard_number = int(account_number[:4])
	if standard_number in EARLIER_AUTOMATIC_ACCOUNTS[skr]:
		return (None, None)

	is_individual_account = account_number[4:].strip("0") != ""
	for first, last, rate, tax_account in AUTOMATIC_ACCOUNTS[skr]:
		if not first <= standard_number <= last:
			continue

		# An individual account such as 84001 is assumed to be automatic, but its rate is not safe.
		if rate is None or is_individual_account:
			return (None, None)

		return (rate, str(tax_account).ljust(account_number_length, "0"))

	return None
