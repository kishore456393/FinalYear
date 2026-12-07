type DepartmentAreas = { areas: { id: string; name: string }[] };

export const cameraAreaName = "Main";

export function departmentCameras<T extends { area_id: string }>(
  department: DepartmentAreas,
  cameras: T[],
): T[] {
  const areas = new Set(department.areas.map(area => area.id));
  return cameras.filter(camera => areas.has(camera.area_id));
}

export function cameraArea(department: DepartmentAreas) {
  return department.areas.find(area => area.name === cameraAreaName) ?? department.areas[0];
}

export function cameraIsActive(camera: { status: string }): boolean {
  return ["online", "starting", "waiting"].includes(camera.status);
}
