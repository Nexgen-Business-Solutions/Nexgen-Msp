import React from 'react';
import DateField, { type DateTimeFieldProps } from './date/DateField';

export type DateTimePickerProps = DateTimeFieldProps;

/**
 * A day and a time, stored as Frappe stores them ("2026-11-25 14:30:00") and shown without
 * the seconds. Type it (2026-11-25 14:30, 25/11/2026 2:30 pm, now…) or pick the day from the
 * calendar and set the hours and minutes beneath it; Now fills both.
 */
const DateTimePicker: React.FC<DateTimePickerProps> = (props) => <DateField {...props} withClock />;

export default DateTimePicker;
