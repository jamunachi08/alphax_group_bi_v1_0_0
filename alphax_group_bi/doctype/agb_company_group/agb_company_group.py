from frappe.model.document import Document

class AGBCompanyGroup(Document):
    def validate(self):
        seen = set()
        clean = []
        for row in self.companies:
            if row.company and row.company not in seen:
                seen.add(row.company)
                clean.append(row)
        self.companies = clean
