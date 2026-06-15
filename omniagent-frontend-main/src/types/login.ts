// define types for login info

export interface LoginInfo {
  accessToken: string;
  refreshToken: string;
}

export type DecodedUserInfo = Partial<{
  aud: string;
  oauthId: string;
  exp: number;
  iss: string;
  jti: string;
  name: string;
  sub: string;
  subjectAttributes: Partial<SubjectAttributes>;
  tokenType: string;
}>;

interface SubjectAttributes {
  basicAttributes: Partial<BasicAttributes>;
}

interface BasicAttributes {
  oauthId: string;
  email: string;
  employeeId: string;
  supervisoryOrg: string;
  supervisoryOrgId: string;
  workerType: string;
  workerSubType: string;
  managerEmail: string;
  managerId: string;
  country: string;
  location: string;
  department: string;
  vertical: string;
  verticalCode: string;
  costCenter: string;
  costCenterCode: string;
  product: string;
  productCode: string;
  jobFamily: string;
  jobFamilyGroup: string;
  jobFamilyId: string;
  jobFamilyGroupId: string;
  departmentId: string;
  company: string;
  companyId: string;
  jobProfile: string;
  jobProfileCode: string;
  division: string;
  compensationGrade: string;
}
