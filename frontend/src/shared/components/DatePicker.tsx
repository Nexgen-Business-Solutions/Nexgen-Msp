import React from 'react';
import DateField, { type DateFieldProps } from './date/DateField';

export type DatePickerProps = DateFieldProps;

/**
 * A day, stored as "2026-11-25". Type it (2026-11-25, 25/11/2026, 25 Nov 2026, today, +7…)
 * or pick it from the calendar, which has month and year views, Today and Clear. On a phone
 * the calendar opens as a sheet from the bottom.
 */
const DatePicker: React.FC<DatePickerProps> = (props) => <DateField {...props} withClock={false} />;

export default DatePicker;
