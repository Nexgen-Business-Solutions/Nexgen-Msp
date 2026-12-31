import { createBrowserRouter, Navigate } from 'react-router-dom';
import LoginScreen from '@/features/auth/pages/LoginScreen';
import ForgotPassword from '@/features/auth/pages/ForgotPassword';
import ResetPassword from '@/features/auth/pages/ResetPassword';
import AppLayout from '@/shared/layout/AppLayout';
import AuthGuard from './guards/AuthGuard';
import GuestGuard from './guards/GuestGuard';
import AccessGuard from './guards/AccessGuard';
import UnauthorizedGuard from './guards/UnauthorizedGuard';
import UnauthorizedScreen from '@/features/auth/pages/UnauthorizedScreen';
import RoleHome from './RoleHome';
import PortalUsers from '@/features/portal/pages/PortalUsers';
import PortalDevices from '@/features/portal/pages/PortalDevices';
import PortalServices from '@/features/portal/pages/PortalServices';
import PortalRequests from '@/features/portal/pages/PortalRequests';
import PortalInvoiceDetail from '@/features/portal/pages/PortalInvoiceDetail';
import PortalBilling from '@/features/portal/pages/PortalBilling';
import NewServiceRequest from '@/features/portal/pages/NewServiceRequest';
import InternalGuard from './guards/InternalGuard';
import RequestsList from '@/features/internal/pages/RequestsList';
import RequestDetail from '@/features/internal/pages/RequestDetail';
import UsersList from '@/features/internal/pages/UsersList';
import UserDetail from '@/features/internal/pages/UserDetail';
import DeviceDetail from '@/features/internal/pages/DeviceDetail';
import ServiceDetail from '@/features/internal/pages/ServiceDetail';
import ServiceRedirect from '@/features/internal/pages/ServiceRedirect';
import TeamList from '@/features/internal/pages/TeamList';
import AccountDetail from '@/features/internal/pages/AccountDetail';
import DevicesList from '@/features/internal/pages/DevicesList';
import ActivityLog from '@/features/internal/pages/ActivityLog';
import Settings from '@/features/internal/pages/Settings';
import NotificationSettings from '@/features/internal/pages/NotificationSettings';
import ItemIntegrityReview from '@/features/internal/pages/ItemIntegrityReview';
import PortalRequestDetail from '@/features/portal/pages/PortalRequestDetail';
import RoleDetail from './RoleDetail';
import InvoiceGuard from './guards/InvoiceGuard';
import AdminGuard from './guards/AdminGuard';
import CustomersList from '@/features/internal/pages/CustomersList';
import CustomerProfiles from '@/features/internal/pages/CustomerProfiles';
import CustomerProfile from '@/features/internal/pages/CustomerProfile';
import ServicesList from '@/features/internal/pages/ServicesList';
import CustomerContract from '@/features/internal/pages/CustomerContract';
import Billing from '@/features/internal/pages/Billing';
import NewBillingRun from '@/features/internal/pages/NewBillingRun';
import BillingRunDetail from '@/features/internal/pages/BillingRunDetail';
import SalesInvoiceDetail from '@/features/internal/pages/SalesInvoiceDetail';

export const router = createBrowserRouter([
  {
    path: '/msp/login',
    element: (
      <GuestGuard>
        <LoginScreen />
      </GuestGuard>
    ),
  },
  {
    path: '/msp/forgot-password',
    element: <ForgotPassword />,
  },
  {
    path: '/msp/reset-password',
    element: <ResetPassword />,
  },
  {
    // the denial screen sits outside the layout and outside `AccessGuard`: it is what a
    // refusal lands on, so guarding it with the rule that refused would never settle
    path: '/msp/unauthorized',
    element: (
      <AuthGuard>
        <UnauthorizedGuard>
          <UnauthorizedScreen />
        </UnauthorizedGuard>
      </AuthGuard>
    ),
  },
  {
    path: '/msp',
    element: (
      <AuthGuard>
        <AccessGuard>
          <AppLayout />
        </AccessGuard>
      </AuthGuard>
    ),
    children: [
      { index: true, handle: { scopedView: 'home' }, element: <RoleHome /> },
      {
        path: 'invoices',
        element: (
          <InvoiceGuard>
            <PortalBilling />
          </InvoiceGuard>
        ),
      },
      {
        path: 'invoices/:name',
        element: (
          <InvoiceGuard>
            <PortalInvoiceDetail />
          </InvoiceGuard>
        ),
      },
      { path: 'customer-profiles', element: <CustomerProfiles /> },
      { path: 'customer-profiles/:customer', element: <CustomerProfile /> },
      { path: 'requests/new', element: <NewServiceRequest /> },
      {
        path: 'requests',
        handle: { scopedView: 'resource' },
        element: <RoleDetail portal={<PortalRequests />} internal={<RequestsList />} />,
      },
      {
        path: 'users',
        handle: { scopedView: 'resource' },
        element: <RoleDetail portal={<PortalUsers />} internal={<UsersList />} />,
      },
      {
        path: 'users/:name',
        handle: { scopedView: 'resource' },
        element: <RoleDetail portal={<UserDetail portal />} internal={<UserDetail />} />,
      },
      {
        path: 'devices',
        handle: { scopedView: 'resource' },
        element: <RoleDetail portal={<PortalDevices />} internal={<DevicesList />} />,
      },
      {
        path: 'devices/:name',
        handle: { scopedView: 'resource' },
        element: <RoleDetail portal={<DeviceDetail portal />} internal={<DeviceDetail />} />,
      },
      {
        path: 'activity',
        element: (
          <InternalGuard>
            <ActivityLog />
          </InternalGuard>
        ),
      },
      {
        path: 'accounts',
        element: (
          <AdminGuard>
            <TeamList />
          </AdminGuard>
        ),
      },
      {
        path: 'accounts/:email',
        element: (
          <AdminGuard>
            <AccountDetail />
          </AdminGuard>
        ),
      },
      {
        path: 'settings',
        element: (
          <AdminGuard>
            <Settings />
          </AdminGuard>
        ),
      },
      {
        path: 'notifications',
        element: (
          <AdminGuard>
            <NotificationSettings />
          </AdminGuard>
        ),
      },
      {
        path: 'item-integrity',
        element: (
          <AdminGuard>
            <ItemIntegrityReview />
          </AdminGuard>
        ),
      },
      {
        path: 'services',
        handle: { scopedView: 'resource' },
        element: (
          <RoleDetail
            portal={<PortalServices />}
            internal={
              <AdminGuard>
                <ServicesList />
              </AdminGuard>
            }
          />
        ),
      },
      {
        path: 'services/detail',
        element: (
          <AdminGuard>
            <ServiceDetail />
          </AdminGuard>
        ),
      },
      {
        // kept so historical links still open
        path: 'services/:name',
        element: <ServiceRedirect />,
      },
      {
        path: 'customers',
        element: (
          <AdminGuard>
            <CustomersList />
          </AdminGuard>
        ),
      },
      {
        // one customer, one screen: the counters, the contract and the pricing together,
        // because everything the old overview showed was editable from here anyway
        path: 'customers/:customer',
        element: (
          <AdminGuard>
            <CustomerContract />
          </AdminGuard>
        ),
      },
      {
        path: 'customers/:customer/contract',
        element: (
          <AdminGuard>
            <CustomerContract />
          </AdminGuard>
        ),
      },
      {
        path: 'billing',
        element: (
          <AdminGuard>
            <Billing />
          </AdminGuard>
        ),
      },
      {
        path: 'billing/new',
        element: (
          <AdminGuard>
            <NewBillingRun />
          </AdminGuard>
        ),
      },
      {
        path: 'billing/invoices/:name',
        element: (
          <AdminGuard>
            <SalesInvoiceDetail />
          </AdminGuard>
        ),
      },
      {
        path: 'billing/:name',
        element: (
          <AdminGuard>
            <BillingRunDetail />
          </AdminGuard>
        ),
      },
      {
        path: 'requests/:name',
        handle: { scopedView: 'resource' },
        element: <RoleDetail portal={<PortalRequestDetail />} internal={<RequestDetail />} />,
      },
    ],
  },
  {
    path: '*',
    element: <Navigate to="/msp" replace />,
  },
]);
