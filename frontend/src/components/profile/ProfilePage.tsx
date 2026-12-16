import React from "react"

import { Tabs } from 'antd'
import type { TabsProps } from 'antd'
import PageContainer from "../PageContainer"
import AppPageHeader from "../AppPageHeader"
import ProfileContent from "./ProfileContent"
import useHashURL from "../../hooks/useHashURL"

const ProfilePage = () => {
  const [activeKey, setActiveKey] = useHashURL('user')
  
  const items: TabsProps['items'] = [
  {
    key: 'user',
    label: 'User',
    children: <ProfileContent />,
  },
  {
    key: 'preferences',
    label: 'Preferences',
    children: 'PREFERENCES',
  },
];

  return (
    <PageContainer>
      <AppPageHeader title='Profile'/>
      <Tabs activeKey={activeKey} onChange={setActiveKey} items={items} size="large" type="card" style={{padding: "1em"}}/>
    </PageContainer>
  )
}

export default ProfilePage;
