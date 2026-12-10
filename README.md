## ERPNext - DATEV Integration

Integration between [ERPNext](https://github.com/frappe/erpnext) and DATEV.

- [DATEV Unternehmen Online](https://www.datev.de/web/de/mydatev/online-anwendungen/datev-unternehmen-online/)

    When a voucher is submitted, it will be sent to DATEV Unternehmen Online by email. Either by converting the document to PDF first (outgoing vouchers) or by sending files attached to the document (incoming vouchers).

- DATEV CSV Export

    Export raw **GL Entries** from ERPNext in the DATEV CSV format.

## Install on Frappe Cloud

1. Go to https://frappecloud.com/dashboard/#/sites and click the "New Site" button.
2. In Step 2 ("Select apps to install"), select "ERPNext" and "DATEV Unternehmen Online Integration".
3. Complete the new site wizard.


## Setup DATEV CSV Export

1. DATEV Settings

    Configure you client number, you tax consultant's number and a temporary against account. We recommend keeping the default against account "9090" as described in the [DATEV Help Center](https://apps.datev.de/help-center/documents/1002764).

2. DATEV Report

    Now you can use the report "DATEV". This is a preview of the transactions data. It can be exported, along with the master data, as zip file via the report's menu. Your tax xonsultant can then import your GL Entries into his DATEV system.

3. Generic Settings and Remarks

    The "Remarks" field in Sales and Purchase Invoices is used for the column "Buchungstext". We recommend to use this for a short description of the contents of the invoice. If left blank, ERPNext populates this field with a generic text, that will say nothing about the invoice itself. The field length is limited in the DATEV Export to 60 characters.
    The DATEV Export will contain the due date of sales and purchase invoices by default, on the row of the receivable or payable account. This may cause OPOS warnings during the import. You can exclude the due date in the DATEV Settings.
    OPOS (Offene Posten) is not supported by this app.

4. Export Mode (optional)

    By default, each **GL Entry** is exported as one row against the temporary against account. Two settings in **DATEV Settings** change this. Both are off by default and work independently.

    - _Debtor/Creditor Number as Account_ (`debtor_creditor_number_as_account`)

        A row on a receivable or payable account gets the _Debtor/Creditor Number_ of the party as "Konto". The number comes from the _Accounts_ table of the **Customer** or **Supplier**. The number replaces only the _Account_ of the same row in the _Accounts_ table. If this _Account_ is empty, it replaces the _Default Receivable Account_ or _Default Payable Account_ of the **Company**. All other rows keep their account number: rows of a party without a number, and rows on another receivable or payable account, for example an advance account or an account that is set only on the **Customer Group** or **Supplier Group**. If the number is exported as account, "Beleginfo 4" does not repeat it.

    - _Export Against Accounts_ (`export_against_accounts`)

        A row gets its real against account as "Gegenkonto" where the voucher allows it. A voucher fits if its debit side or its credit side has only one account. This account becomes "Konto", and each row of the other side becomes one row of the export. "Beleginfo 2" (the against voucher) stays empty if it is the voucher itself. Example: a **Sales Invoice** with "100.00" on account "4400" and "19.00" on account "3806" is exported as one row with "119.00", "Konto" = receivable account, "Gegenkonto" = "4400".

        The export uses these DATEV automatic accounts ("Automatikkonten"): the accounts of the standard SKR03 and SKR04 with one fixed tax rate of 19 % or 7 %, for example "8400" and "8300" (SKR03) or "4400", "4300", "5400" and "5300" (SKR04). For a row on such an account, the export adds the posted tax to the amount and omits the tax row. It does this only if DATEV will calculate exactly the posted tax from the gross amount.

        The "BU-Schlüssel" "40" disables the automatic function of DATEV for one row. The export sets it on a row with an automatic account in these cases:

        - The automatic account has no fixed rate of 19 % or 7 % (for example tax-free revenue, intra-community supply or acquisition, § 13b, cash discounts).
        - The posted tax is different from the tax that DATEV will calculate, or the voucher has no tax row for the account.
        - The voucher is in a foreign currency.
        - The posting date is before 2021-01-01.
        - The automatic account is in the column "Konto", because it is the only account of its side.

        The tax row is then exported as posted. Rows without an automatic account never get a "BU-Schlüssel".

        These vouchers are exported as in the default mode, against the temporary against account: opening entries, **Period Closing Vouchers**, vouchers with more than one account on each side, vouchers with the same account on the debit side and on the credit side, vouchers where the rows of the "Konto" belong to different parties, and vouchers with a row that has no account number.

        Preconditions:

        - The **Company** uses the standard SKR03 or SKR04, and the account functions are not changed in DATEV.
        - The account numbers in ERPNext are equal to the account numbers in DATEV.
        - The **Company** pays VAT on invoiced amounts ("Soll-Versteuerung").

        Only the gross rows use the automatic function of DATEV. For rows with "40" and rows against the temporary against account, DATEV gets the amounts as posted, as in the default mode. Ask your tax consultant if the VAT return in DATEV needs more information for these rows.

        We recommend a test import together with your tax consultant before you use this setting for real data.

> [!IMPORTANT]
> ERPNext does not have automatic VAT deduction ("Automatikkonten") on the GL Entry level. In the default mode (_Export Against Accounts_ is off), all rows are exported against the temporary against account. With the default against account "9090", the automation is disabled.
>
> If you use a different against account in the default mode, please ensure to only book to non-automatic accounts in ERPNext. Otherwise, the VAT deduction will be incorrect.

> [!IMPORTANT]
> The DATEV CSV export only includes **GL Entries** with `is_cancelled = 0`.
> That matches ERPNext's ledger reports: cancelled vouchers (and their reverse rows on a mutable ledger) are omitted so the export reflects the books as they stand.
>
> If a voucher was already imported into DATEV and is later cancelled in ERPNext, the next export will **not** send a reversing entry. DATEV keeps the original booking while ERPNext no longer does.
>
> To keep DATEV in sync after something was already exported, either:
> - enable _Enable Immutable Ledger_ in **Accounts Settings** (cancel posts a live reverse that is still exported), or
> - do not cancel; post a reversing **Journal Entry** and export that instead.

## Setup DATEV Unternehmen Online [en]

1. Open **DATEV Unternehmen Online Settings**
2. Enable the integration
3. Select the _Email Account_ that should be used to send receipts to DATEV Unternehmen Online
4. Add a row to the table
5. Select the _Voucher Type_ (**Sales Invoice**, **Purchase Invoice** or **Expense Claim**)
6. Paste the target email address provided by DATEV Unternehmen Online ([DATEV Help Center](https://apps.datev.de/help-center/documents/1007550))
8. Enable "Add Attachments" or "Add Print"
9. Save

![datev-unternehmen-online-settings](https://user-images.githubusercontent.com/14891507/155744820-f7eb3aa7-ba36-4a66-aa12-80e75fc467de.png)

## Einrichtung DATEV Unternehmen Online [de]

1. Öffnen Sie **DATEV Unternehmen Online-Einstellungen** (engl. **DATEV Unternehmen Online Settings**)
2. Aktivieren Sie die Integration
3. Wählen Sie das _E-Mail-Konto_ (engl. _Email Account_) aus, das für den Versand von Belegen an DATEV Unternehmen Online verwendet werden soll
4. Fügen Sie der Tabelle eine Zeile hinzu
5. Wählen Sie die _Belegart_ (engl. _Voucher Type_)
6. Fügen Sie die für diese Belegart von DATEV Unternehmen Online bereitgestellte Ziel-E-Mail-Adresse ein (mehr dazu im [DATEV Help Center](https://apps.datev.de/help-center/documents/1007550))
    > **Achtung:** Die E-Mail-Adresse des Senders muss mit dem in Schritt 3 ausgewählten E-Mail-Konto übereinstimmen
8. Aktivieren Sie "Anhänge hinzufügen" oder "Druck hinzufügen".
9. Speichern Sie die **DATEV Unternehmen Online-Einstellungen**

## Kompatibilität mit _PDF on Submit_

Falls Sie [PDF on Submit](https://github.com/alyf-de/erpnext_pdf-on-submit) für dieselbe Belegart verwenden, wählen Sie "Anhänge hinzufügen" statt "Druck hinzufügen". _PDF on Submit_ fügt dann die PDF-Datei als Anhang zum Beleg hinzu und die DATEV-Integration versendet diesen.

## Disclaimer

"DATEV" and "DATEV Unternehmen Online" are trademarks of [DATEV eG](https://www.datev.de/). This integration is not approved or endorsed by DATEV eG.

## License

GPLv3
